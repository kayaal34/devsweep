"""Installed programs with their last-used date (Windows).

Sources:
  * Uninstall registry keys: name, size, install date, uninstaller.
  * UserAssist (HKCU): when the user last started a program from Explorer,
    the Start menu or a shortcut. Stored ROT13-encoded with a FILETIME.
  * The program's own folder in AppData: apps write settings there when used.

Removal always runs the program's own uninstaller; we never delete program
files by hand.
"""
from __future__ import annotations
from .i18n import _

import codecs
import datetime as dt
import os
import re
import struct
from concurrent.futures import ThreadPoolExecutor

from . import rules as R
from .scanner import Item
from .utils import IS_WIN, dir_size, path_vars

UNINSTALL_KEYS = [
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKLM", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
]
# Dependencies other programs need; removing them breaks things.
HIDE = re.compile(
    r"redistributable|runtime|\.net |\.net$|^microsoft \.net|windows sdk|software development kit|"
    r"driver|chipset|update for|hotfix|security update|webview2|microsoft edge|"
    r"microsoft update health|windows pc health|sistem durumu denetimi|vcredist|directx|bonjour|^vs_|"
    r"intel\(r\)|realtek|nvidia (physx|graphics|hd audio|frameview)|amd (chipset|software)|"
    r"^python \d.*(launcher|core|libraries|documentation|test suite|tcl|pip|executables|"
    r"development|standard library|add to path|utility scripts)", re.I)

# Windows "known folder" GUIDs used inside UserAssist names.
KNOWN_FOLDERS = {
    "{6D809377-6AF0-444B-8957-A3773F02200E}": os.environ.get("ProgramW6432", r"C:\Program Files"),
    "{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}": os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
    "{F38BF404-1D43-42F2-9305-67DE0B28FC23}": os.environ.get("WINDIR", r"C:\Windows"),
    "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}": os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32"),
    "{F1B32785-6FBA-4FCF-9D55-7B8E7F157091}": os.environ.get("LOCALAPPDATA", ""),
    "{3EB685DB-65F9-4CF6-A03A-E3EF65729F3D}": os.environ.get("APPDATA", ""),
}


def _filetime(ft: int) -> float:
    if not ft:
        return 0.0
    try:
        return (dt.datetime(1601, 1, 1, tzinfo=dt.timezone.utc)
                + dt.timedelta(microseconds=ft // 10)).timestamp()
    except (OverflowError, OSError, ValueError):
        return 0.0


def user_assist() -> list[tuple[str, float]]:
    """[(resolved path or shortcut name (lower-case), last_run_timestamp)]"""
    if not IS_WIN:
        return []
    import winreg
    out: list[tuple[str, float]] = []
    base = r"Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist"
    try:
        root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, base)
    except OSError:
        return out
    with root:
        for i in range(winreg.QueryInfoKey(root)[0]):
            try:
                with winreg.OpenKey(root, winreg.EnumKey(root, i) + r"\Count") as c:
                    for j in range(winreg.QueryInfoKey(c)[1]):
                        name, data, _t = winreg.EnumValue(c, j)
                        if not isinstance(data, bytes) or len(data) < 68:
                            continue
                        ts = _filetime(struct.unpack_from("<Q", data, 60)[0])
                        if not ts:
                            continue
                        name = codecs.decode(name, "rot13")
                        for guid, folder in KNOWN_FOLDERS.items():
                            if name.upper().startswith(guid) and folder:
                                name = folder + name[len(guid):]
                                break
                        out.append((os.path.normcase(name), ts))
            except OSError:
                continue
    return out


def _clean_name(name: str) -> str:
    """'Zoom Workplace (64-bit) 6.2.1' -> 'zoom workplace'"""
    name = re.sub(r"\(.*?\)", "", name)
    name = re.sub(r"\s+v?\d[\d.\-]*.*$", "", name)
    return name.strip().lower()


def _exe_from(cmd: str) -> str:
    cmd = (cmd or "").strip().split(",")[0].strip()
    if cmd.startswith('"'):
        return cmd[1:].split('"', 1)[0]
    m = re.match(r"(.+?\.exe)\b", cmd, re.I)
    return m.group(1) if m else cmd


def split_command(cmd: str) -> tuple[str, str]:
    """'"C:\\x\\unins.exe" /S' -> ('C:\\x\\unins.exe', '/S')"""
    cmd = cmd.strip()
    if cmd.startswith('"'):
        exe, _q, rest = cmd[1:].partition('"')
        return exe, rest.strip()
    m = re.match(r"(.+?\.exe)(.*)$", cmd, re.I)
    if m:
        return m.group(1), m.group(2).strip()
    exe, _q, rest = cmd.partition(" ")
    return exe, rest


def _read_programs() -> list[dict]:
    import winreg
    hives = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER}
    progs: dict[str, dict] = {}
    for hive, path in UNINSTALL_KEYS:
        try:
            root = winreg.OpenKey(hives[hive], path)
        except OSError:
            continue
        with root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    sub = winreg.EnumKey(root, i)
                    with winreg.OpenKey(root, sub) as k:
                        vals = {}
                        for j in range(winreg.QueryInfoKey(k)[1]):
                            n, v, _t = winreg.EnumValue(k, j)
                            vals[n] = v
                except OSError:
                    continue
                name = str(vals.get("DisplayName") or "").strip()
                if (not name or vals.get("SystemComponent") == 1 or vals.get("ParentKeyName")
                        or str(vals.get("ReleaseType", "")).lower() in ("update", "hotfix", "security update")
                        or not vals.get("UninstallString") or HIDE.search(name)):
                    continue
                key = name.lower()
                if key in progs:  # same program registered twice: keep the richer one
                    if progs[key].get("EstimatedSize") or not vals.get("EstimatedSize"):
                        continue
                vals["_id"] = f"{hive}\\{sub}"
                progs[key] = vals
    return list(progs.values())


def _appdata_activity(clean: str, publisher: str, folders: dict[str, str]) -> float:
    """Newest mtime of %APPDATA%/%LOCALAPPDATA% folders named like the app."""
    newest = 0.0
    names = {clean, clean.replace(" ", "")}
    first = clean.split(" ")[0] if clean else ""
    pub = (publisher or "").lower().replace(",", "").replace(" inc.", "").replace(" inc", "").strip()
    for low, path in folders.items():
        hit = low in names or (pub and low == pub and first and os.path.isdir(os.path.join(path, first)))
        if not hit:
            continue
        try:
            with os.scandir(path) as it:
                for e in it:
                    try:
                        newest = max(newest, e.stat(follow_symlinks=False).st_mtime)
                    except OSError:
                        continue
        except OSError:
            continue
    return newest


def _generic_roots() -> set[str]:
    v = path_vars()
    roots = [v["home"], v["local"], v["roaming"], os.path.join(v["local"], "Programs")]
    roots += [f for f in KNOWN_FOLDERS.values() if f]
    roots += [f"{d}:\\" for d in "CDEFGH"]
    return {os.path.normcase(os.path.normpath(r)) for r in roots}


def find_programs(progress=None) -> list[Item]:
    if not IS_WIN:
        return []
    assist = user_assist()
    v = path_vars()
    folders: dict[str, str] = {}
    for base in (v["roaming"], v["local"]):
        try:
            with os.scandir(base) as it:
                for e in it:
                    if e.is_dir(follow_symlinks=False):
                        folders.setdefault(e.name.lower(), e.path)
        except OSError:
            continue

    items: list[Item] = []
    for p in _read_programs():
        name = str(p["DisplayName"]).strip()
        clean = _clean_name(name)
        loc = str(p.get("InstallLocation") or "").strip().strip('"').rstrip("\\/")
        exe = _exe_from(str(p.get("DisplayIcon") or ""))
        if not loc and exe.lower().endswith(".exe"):
            loc = os.path.dirname(exe)
        if loc and (not os.path.isdir(loc) or os.path.normcase(os.path.normpath(loc + os.sep)) in _generic_roots()):
            loc = ""
        loc_key = os.path.normcase(loc) + os.sep if loc else None

        # last used from UserAssist: exe inside install dir, or a shortcut with the app name
        last = 0.0
        for entry, ts in assist:
            if loc_key and entry.startswith(loc_key):
                last = max(last, ts)
            elif entry.endswith(".lnk") and clean and len(clean) > 2:
                base = os.path.splitext(os.path.basename(entry))[0]
                if base == clean or base.startswith(clean) or clean.startswith(base) and len(base) > 3:
                    last = max(last, ts)
        source = _("Windows kullanım kaydı") if last else ""
        ad = _appdata_activity(clean, str(p.get("Publisher") or ""), folders)
        if ad > last:
            last, source = ad, _("uygulama ayar klasörü")

        installed = 0.0
        m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", str(p.get("InstallDate") or ""))
        if m:
            try:
                installed = dt.datetime(int(m[1]), int(m[2]), int(m[3])).timestamp()
            except ValueError:
                pass

        note = ""
        if not last:
            note = _("Açıldığına dair kayıt bulunamadı") + (_(" (tarih kurulum tarihidir).") if installed else ".")
        size = int(p.get("EstimatedSize") or 0) * 1024 if isinstance(p.get("EstimatedSize"), int) else 0
        publisher = str(p.get("Publisher") or "").strip()
        version = str(p.get("DisplayVersion") or "").strip()
        desc = " · ".join(x for x in (publisher, _("sürüm {v}").format(v=version) if version else "",
                                      _("son kullanım kaynağı: {s}").format(s=source) if source else "") if x)
        items.append(Item(
            id=f"app:{p['_id']}", category="programs", name=name, risk=R.CAUTION,
            description=desc or _("Kurulu program"), paths=[loc] if loc else [], kind="app",
            size=size, last_modified=last or installed, note=note,
            extra={"uninstall": str(p["UninstallString"]), "installed": installed,
                   "last_used": last, "needs_size": not size and bool(loc)},
        ))

    todo = [i for i in items if i.extra["needs_size"]]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for i, (size, _f, _n) in zip(todo, pool.map(lambda it: dir_size(it.paths[0]), todo)):
            i.size = size
    return items


def run_uninstaller(item: Item) -> tuple[bool, str]:
    """Start the program's own uninstaller (Windows asks for admin if needed)."""
    if not IS_WIN:
        return False, _("Sadece Windows'ta destekleniyor.")
    import ctypes
    exe, args = split_command(item.extra.get("uninstall", ""))
    if not exe:
        return False, _("Kaldırma komutu bulunamadı.")
    rc = ctypes.windll.shell32.ShellExecuteW(None, "open", exe, args or None, None, 1)
    if rc <= 32:
        return False, _("Kaldırıcı başlatılamadı (kod {rc}). Windows Ayarlar > Uygulamalar'dan deneyebilirsin.").format(rc=rc)
    return True, _("Kaldırıcı açıldı. Pencerede adımları tamamla, sonra 'Yeniden tara'ya bas.")


def open_windows_apps_settings() -> None:
    if IS_WIN:
        os.startfile("ms-settings:appsfeatures")  # noqa: S606 - Windows Settings page
