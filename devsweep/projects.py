"""Find rebuildable folders inside the user's projects (node_modules, build...)."""
from __future__ import annotations
from .i18n import _

import glob
import os
import string
import time
from dataclasses import dataclass

from . import rules as R
from .scanner import Item
from .utils import IS_WIN, is_link, known_user_folders


@dataclass(frozen=True)
class Artifact:
    folder: str               # folder name to look for
    label: str
    markers: tuple[str, ...]  # files that must exist in the parent ("" = no check)
    risk: str
    regen: str                # how it comes back


ARTIFACTS = [
    Artifact("node_modules", "node_modules", ("package.json",), R.CAUTION, "npm / pnpm / yarn install"),
    Artifact(".next", "Next.js build", ("package.json",), R.SAFE, "next build / next dev"),
    Artifact(".nuxt", "Nuxt build", ("package.json",), R.SAFE, "nuxt dev"),
    Artifact(".svelte-kit", "SvelteKit build", ("package.json",), R.SAFE, "vite dev"),
    Artifact(".turbo", _("Turborepo önbelleği"), ("package.json",), R.SAFE, "turbo run"),
    Artifact(".parcel-cache", _("Parcel önbelleği"), ("package.json",), R.SAFE, "parcel"),
    Artifact(".angular", _("Angular önbelleği"), ("angular.json",), R.SAFE, "ng serve"),
    Artifact(".expo", _("Expo önbelleği"), ("app.json", "package.json"), R.SAFE, "expo start"),
    Artifact(".venv", _("Python sanal ortamı"), ("",), R.CAUTION, "python -m venv + pip install"),
    Artifact("venv", _("Python sanal ortamı"), ("",), R.CAUTION, "python -m venv + pip install"),
    Artifact("target", "Rust / Maven build", ("Cargo.toml", "pom.xml"), R.SAFE, "cargo build / mvn package"),
    Artifact("build", "Flutter / Gradle build", ("pubspec.yaml", "build.gradle", "build.gradle.kts"),
             R.SAFE, "flutter build / gradle build"),
    Artifact(".gradle", _("Proje Gradle önbelleği"), ("settings.gradle", "settings.gradle.kts",
             "build.gradle", "build.gradle.kts"), R.SAFE, "gradle build"),
    Artifact(".cxx", "Android NDK build", ("build.gradle", "build.gradle.kts"), R.SAFE, "gradle build"),
    Artifact(".dart_tool", _("Dart araç önbelleği"), ("pubspec.yaml",), R.SAFE, "flutter pub get"),
    Artifact("Pods", "CocoaPods", ("Podfile",), R.CAUTION, "pod install"),
    Artifact("obj", _(".NET ara dosyalar"), ("*.csproj", "*.fsproj", "*.vbproj"), R.SAFE, "dotnet build"),
    Artifact("bin", _(".NET çıktıları"), ("*.csproj", "*.fsproj", "*.vbproj"), R.SAFE, "dotnet build"),
]
BY_NAME: dict[str, list[Artifact]] = {}
for a in ARTIFACTS:
    BY_NAME.setdefault(a.folder, []).append(a)

# Never walk into these.
PRUNE = {
    "windows", "program files", "program files (x86)", "programdata", "$recycle.bin",
    "system volume information", "recovery", "perflogs", "msocache", "appdata", "library",
    "applications", "users", "intel", "amd", "nvidia", "onedrivetemp", "$windows.~bt",
    "$windows.~ws", "windows.old", "config.msi", "esd", "inetpub", "wpsystem", "site-packages", "proc", "sys", "dev", "snap",
}
MAX_DEPTH = 7


def _parent_matches(parent: str, art: Artifact, folder: str) -> bool:
    for m in art.markers:
        if m == "":
            # venv: must really be a virtual environment
            return os.path.isfile(os.path.join(folder, "pyvenv.cfg"))
        if any(c in m for c in "*?"):
            if glob.glob(os.path.join(glob.escape(parent), m)):
                return True
        elif os.path.exists(os.path.join(parent, m)):
            return True
    return False


def default_roots() -> list[str]:
    """Home, Desktop/Documents, plus non-system top-level folders of each drive."""
    roots = [os.path.expanduser("~")] + known_user_folders()
    if IS_WIN:
        drives = [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
        for drive in drives:
            try:
                with os.scandir(drive) as it:
                    for e in it:
                        if (e.is_dir(follow_symlinks=False) and not is_link(e)
                                and e.name.lower() not in PRUNE and not e.name.startswith(("$", "."))):
                            roots.append(e.path)
            except OSError:
                continue
    out: list[str] = []
    for r in roots:
        r = os.path.normpath(r)
        if r not in out:
            out.append(r)
    return out


def _project_activity(project: str, skip: set[str]) -> float:
    """Newest mtime of the project's own top-level entries (ignores artifacts)."""
    newest = 0.0
    try:
        with os.scandir(project) as it:
            for e in it:
                if e.name in skip or e.name in BY_NAME or e.name == ".git":
                    continue
                try:
                    newest = max(newest, e.stat(follow_symlinks=False).st_mtime)
                except OSError:
                    continue
    except OSError:
        pass
    return newest


def find_artifacts(roots: list[str] | None = None, cancel=None, progress=None) -> list[Item]:
    """Walk roots and return one Item per artifact folder (sizes not measured)."""
    roots = roots or default_roots()
    found: dict[str, Item] = {}
    seen_dirs: set[str] = set()
    stack: list[tuple[str, int]] = [(r, 0) for r in reversed(roots)]
    visited = 0
    while stack:
        if cancel is not None and cancel.is_set():
            break
        cur, depth = stack.pop()
        key = os.path.normcase(cur)
        if key in seen_dirs:
            continue
        seen_dirs.add(key)
        visited += 1
        if progress and visited % 200 == 0:
            progress(cur)
        try:
            with os.scandir(cur) as it:
                entries = [e for e in it if e.is_dir(follow_symlinks=False) and not is_link(e)]
        except OSError:
            continue
        for e in entries:
            name = e.name
            if name in BY_NAME:
                for art in BY_NAME[name]:
                    if _parent_matches(cur, art, e.path):
                        found[e.path] = _make_item(e.path, cur, art)
                        break
                continue  # never descend into an artifact-named folder
            low = name.lower()
            if low in PRUNE or name.startswith((".", "$")) or depth + 1 > MAX_DEPTH:
                continue
            stack.append((e.path, depth + 1))
    return list(found.values())


GENERIC = {"app", "apps", "android", "ios", "frontend", "backend", "web", "client", "server",
           "packages", "nextjs", "src", "mobile", "api", "ui", "core", "lib", "libs"}


def _project_label(project: str) -> str:
    """'C:/YDS APP/android/app' -> 'YDS APP/android/app' (skip generic names)."""
    parts = [os.path.basename(project) or project]
    cur = project
    for _ in range(3):
        if parts[0].lower() not in GENERIC:
            break
        cur = os.path.dirname(cur)
        name = os.path.basename(cur)
        if not name:
            break
        parts.insert(0, name)
    return "/".join(parts)


def _make_item(path: str, project: str, art: Artifact) -> Item:
    activity = _project_activity(project, set())
    proj_name = _project_label(project)
    return Item(
        id=f"proj:{path}", category="projects", name=f"{proj_name} › {art.folder}",
        risk=art.risk,
        description=_("{label}. Geri getirmek için projede: {cmd}").format(label=art.label, cmd=art.regen),
        paths=[path], last_modified=activity,
    )


def days_since(ts: float) -> int | None:
    if not ts:
        return None
    return int((time.time() - ts) // 86400)
