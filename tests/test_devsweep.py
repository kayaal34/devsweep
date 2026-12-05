import os
import stat
import sys
import time

import pytest

from devsweep import rules as R
from devsweep.cleaner import clean
from devsweep.projects import find_artifacts
from devsweep.scanner import Item, dedupe_paths, expand_rule, measure, selected_total
from devsweep.utils import OS_KEY, product_key, version_key


def write(path, size=100, age_hours=0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"x" * size)
    if age_hours:
        t = time.time() - age_hours * 3600
        os.utime(path, (t, t))


def make_rule(**kw):
    templates = kw.pop("paths")
    return R.Rule(id="t", name="Test", category="pkg", risk=R.SAFE, description="", **{OS_KEY: templates}, **kw)


@pytest.fixture
def vars_(tmp_path):
    return {"home": str(tmp_path), "local": str(tmp_path / "local"), "roaming": str(tmp_path / "roaming"),
            "temp": str(tmp_path / "temp"), "windir": "", "android_sdk": str(tmp_path / "sdk")}


def test_rule_none_groups_matches(tmp_path, vars_):
    write(str(tmp_path / "local/a/f.bin"), 10)
    write(str(tmp_path / "local/b/f.bin"), 20)
    items = expand_rule(make_rule(paths=["{local}/a", "{local}/b", "{local}/missing"]), vars_)
    assert len(items) == 1 and len(items[0].paths) == 2
    assert measure(items[0]).size == 30


def test_rule_match_with_companion(tmp_path, vars_):
    write(str(tmp_path / ".android/avd/Pixel.avd/disk.img"), 50)
    write(str(tmp_path / ".android/avd/Pixel.ini"), 5)
    items = expand_rule(make_rule(paths=["{home}/.android/avd/*.avd"], itemize="match", companion_ext=".ini"), vars_)
    assert len(items) == 1
    assert items[0].name.endswith("Pixel")
    assert any(p.endswith("Pixel.ini") for p in items[0].paths)


def test_rule_children_filter_and_latest(tmp_path, vars_):
    for name in ("AndroidStudio2024.1", "AndroidStudio2024.2", "Chrome"):
        write(str(tmp_path / "local/Google" / name / "x"), 10)
    items = expand_rule(make_rule(paths=["{local}/Google"], itemize="children",
                                  child_glob=["AndroidStudio*"], mark_latest=True), vars_)
    names = {os.path.basename(i.paths[0]): i for i in items}
    assert set(names) == {"AndroidStudio2024.1", "AndroidStudio2024.2"}  # Chrome protected
    assert names["AndroidStudio2024.2"].risk == R.RISKY
    assert names["AndroidStudio2024.1"].risk == R.SAFE


def test_version_helpers():
    assert version_key("AndroidStudio2024.10") > version_key("AndroidStudio2024.9")
    assert product_key("IntelliJIdea2023.2") == "intellijidea"
    assert product_key("34.0.0") == ""


def test_contents_only_respects_age(tmp_path, vars_):
    write(str(tmp_path / "temp/old.tmp"), 100, age_hours=48)
    write(str(tmp_path / "temp/new.tmp"), 7)
    item = expand_rule(make_rule(paths=["{temp}"], contents_only=True, min_age_hours=24), vars_)[0]
    assert measure(item).size == 100
    item.selected = True
    r = clean([item])
    assert r.freed == 100
    assert os.path.exists(tmp_path / "temp/new.tmp")
    assert os.path.isdir(tmp_path / "temp")  # folder itself kept


def test_dedupe_and_total(tmp_path):
    outer, inner = str(tmp_path / "a"), str(tmp_path / "a" / "b")
    assert dedupe_paths([inner, outer]) == [outer]
    a = Item("a", "pkg", "A", R.SAFE, "", [outer], size=100, selected=True, path_sizes={outer: 100})
    b = Item("b", "pkg", "B", R.SAFE, "", [inner], size=40, selected=True, path_sizes={inner: 40})
    assert selected_total([a, b]) == 100


def test_clean_readonly_and_dry_run(tmp_path):
    f = str(tmp_path / "cache/sub/ro.bin")
    write(f, 64)
    os.chmod(f, stat.S_IREAD)
    item = Item("c", "pkg", "C", R.SAFE, "", [str(tmp_path / "cache")], selected=True)
    r = clean([item], dry_run=True)
    assert r.freed == 64 and os.path.exists(f)
    r = clean([item])
    assert r.freed == 64 and not os.path.exists(tmp_path / "cache")


@pytest.mark.skipif(sys.platform != "win32", reason="junctions are Windows-only")
def test_junction_target_is_never_deleted(tmp_path):
    import _winapi
    precious = tmp_path / "precious"
    write(str(precious / "keep.txt"), 10)
    cache = tmp_path / "cache"
    write(str(cache / "junk.bin"), 10)
    _winapi.CreateJunction(str(precious), str(cache / "link"))
    item = Item("c", "pkg", "C", R.SAFE, "", [str(cache)], selected=True)
    assert measure(item).size == 10  # link not counted
    clean([item])
    assert (precious / "keep.txt").exists()
    assert not cache.exists()


def test_protected_paths_refused(tmp_path):
    home = os.path.expanduser("~")
    item = Item("h", "pkg", "Home", R.SAFE, "", [home], selected=True)
    r = clean([item], dry_run=True)
    assert r.freed == 0 and r.errors


def test_find_artifacts(tmp_path):
    write(str(tmp_path / "web/package.json"), 2)
    write(str(tmp_path / "web/node_modules/lib/index.js"), 30)
    write(str(tmp_path / "notes/node_modules/x.txt"), 5)          # no package.json
    write(str(tmp_path / ".vscode/ext/package.json"), 2)           # hidden: skipped
    write(str(tmp_path / ".vscode/ext/node_modules/a.js"), 5)
    write(str(tmp_path / "py/.venv/pyvenv.cfg"), 5)
    write(str(tmp_path / "py/venv/readme.txt"), 5)                 # not a real venv
    write(str(tmp_path / "rs/Cargo.toml"), 1)
    write(str(tmp_path / "rs/target/debug/app"), 9)
    found = {os.path.relpath(i.paths[0], tmp_path) for i in find_artifacts([str(tmp_path)])}
    assert found == {os.path.join("web", "node_modules"), os.path.join("py", ".venv"),
                     os.path.join("rs", "target")}


def test_all_rules_valid():
    ids = [r.id for r in R.RULES]
    assert len(ids) == len(set(ids))
    cats = dict(R.CATEGORIES)
    for r in R.RULES:
        assert r.category in cats and r.risk in (R.SAFE, R.CAUTION, R.RISKY)
        assert r.itemize in ("none", "match", "children")
        for t in r.windows + r.macos + r.linux:
            t.format(home="", local="", roaming="", temp="", windir="", android_sdk="")


def test_uninstall_command_split():
    from devsweep.apps import _clean_name, split_command
    assert split_command(r'"C:\Program Files\X\unins000.exe" /SILENT') == (r"C:\Program Files\X\unins000.exe", "/SILENT")
    assert split_command("MsiExec.exe /X{1234}") == ("MsiExec.exe", "/X{1234}")
    assert _clean_name("Zoom Workplace (64-bit) 6.2.1") == "zoom workplace"


def test_settings_ignore(tmp_path):
    from devsweep.settings import Settings
    s = Settings(ignored=["npm", str(tmp_path / "keep")])
    a = Item("npm", "pkg", "npm", R.SAFE, "", [str(tmp_path / "x")])
    b = Item("x", "projects", "p", R.SAFE, "", [str(tmp_path / "keep" / "node_modules")])
    c = Item("y", "projects", "p", R.SAFE, "", [str(tmp_path / "keeper")])
    assert s.is_ignored(a) and s.is_ignored(b) and not s.is_ignored(c)


def test_large_and_installer_files(tmp_path, monkeypatch):
    from devsweep import files
    dl = tmp_path / "Downloads"
    write(str(dl / "setup.exe"), 2 * 1024 * 1024, age_hours=24 * 40)
    write(str(dl / "fresh.exe"), 2 * 1024 * 1024)
    write(str(dl / "notes.txt"), 2 * 1024 * 1024, age_hours=24 * 40)
    write(str(tmp_path / "Videos" / "movie.mkv"), 3 * 1024 * 1024)
    monkeypatch.setattr(files, "user_folders", lambda: {"Downloads": str(dl), "Videos": str(tmp_path / "Videos")})
    found = {i.name: i for i in files.find_files(large_mb=3, old_download_days=30)}
    assert set(found) == {"setup.exe", "movie.mkv"}
    assert found["movie.mkv"].risk == R.RISKY


def test_every_module_compiles():
    import pathlib
    import py_compile
    for f in (pathlib.Path(__file__).parent.parent / "devsweep").glob("*.py"):
        py_compile.compile(str(f), doraise=True)


def test_english_translations_complete():
    """Every _() key has an English text with the same {placeholders}."""
    import ast
    import pathlib
    import re
    from devsweep.locale_en import EN
    keys = set()
    for f in (pathlib.Path(__file__).parent.parent / "devsweep").glob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_" and n.args:
                assert isinstance(n.args[0], ast.Constant), f"{f.name}:{n.lineno} non-literal _()"
                keys.add(n.args[0].value)
    missing = sorted(k for k in keys if k not in EN)
    assert not missing, missing[:5]
    ph = re.compile(r"\{\w*\}")
    for k in keys:
        assert sorted(ph.findall(k)) == sorted(ph.findall(EN[k])), k


def test_language_override(monkeypatch):
    from devsweep import i18n
    monkeypatch.setenv("DEVSWEEP_LANG", "en")
    assert i18n.detect() == "en"
    monkeypatch.setenv("DEVSWEEP_LANG", "tr")
    assert i18n.detect() == "tr"


def test_updater_versions_and_check(monkeypatch):
    import io
    import json as _json
    from devsweep import updater
    assert updater.is_newer("0.10.0", "0.9.9") and not updater.is_newer("0.2.0", "0.2.0")
    assert updater.parse_version("v1.2.3-beta") == (1, 2, 3)
    body = {"tag_name": "v99.0.0", "body": "notes", "html_url": "page",
            "assets": [{"name": "DevSweep.exe", "browser_download_url": "u", "size": 5,
                        "digest": "sha256:ABC"}]}
    monkeypatch.setattr(updater.urllib.request, "urlopen",
                        lambda req, timeout=0: io.BytesIO(_json.dumps(body).encode()))
    rel = updater.check()
    assert rel.version == "99.0.0" and rel.url == "u" and rel.size == 5 and rel.sha256 == "abc"
    body["tag_name"] = "v0.0.1"
    assert updater.check() is None


def test_updater_download_verifies(tmp_path, monkeypatch):
    import hashlib
    import io
    from devsweep import updater
    data = b"new exe bytes"
    monkeypatch.setattr(updater.sys, "executable", str(tmp_path / "DevSweep.exe"))
    monkeypatch.setattr(updater.urllib.request, "urlopen", lambda req, timeout=0: io.BytesIO(data))
    good = updater.Release("9.0.0", "", "", url="https://example.invalid/u", size=len(data), sha256=hashlib.sha256(data).hexdigest())
    path = updater.download(good)
    assert open(path, "rb").read() == data
    bad = updater.Release("9.0.0", "", "", url="https://example.invalid/u", size=len(data), sha256="0" * 64)
    with pytest.raises(RuntimeError):
        updater.download(bad)
    assert not (tmp_path / "DevSweep.exe.new").exists()
