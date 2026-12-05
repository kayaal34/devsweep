"""OS helpers: path variables, safe directory sizing, formatting."""
from __future__ import annotations
from .i18n import _

import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
OS_KEY = "windows" if IS_WIN else "macos" if IS_MAC else "linux"

_REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
# Hide console windows of child processes on Windows.
NO_WINDOW = 0x08000000 if IS_WIN else 0


def path_vars() -> dict[str, str]:
    home = str(Path.home())
    if IS_WIN:
        local = os.environ.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local"))
        roaming = os.environ.get("APPDATA", os.path.join(home, "AppData", "Roaming"))
        windir = os.environ.get("WINDIR", r"C:\Windows")
    elif IS_MAC:
        local = os.path.join(home, "Library", "Caches")
        roaming = os.path.join(home, "Library", "Application Support")
        windir = ""
    else:
        local = os.environ.get("XDG_CACHE_HOME", os.path.join(home, ".cache"))
        roaming = os.environ.get("XDG_CONFIG_HOME", os.path.join(home, ".config"))
        windir = ""
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if not sdk:
        sdk = (os.path.join(local, "Android", "Sdk") if IS_WIN else
               os.path.join(home, "Library", "Android", "sdk") if IS_MAC else
               os.path.join(home, "Android", "Sdk"))
    return {"home": home, "local": local, "roaming": roaming,
            "temp": tempfile.gettempdir(), "windir": windir, "android_sdk": sdk}


def expand(template: str, variables: dict[str, str] | None = None) -> str:
    v = variables or path_vars()
    return os.path.normpath(template.format(**v))


def is_link(entry: os.DirEntry) -> bool:
    """True for symlinks AND Windows junctions/reparse points.

    We never walk into these: a junction inside a cache could point at
    real user data elsewhere on the disk.
    """
    try:
        if entry.is_symlink():
            return True
        if IS_WIN:
            st = entry.stat(follow_symlinks=False)
            return bool(getattr(st, "st_file_attributes", 0) & _REPARSE)
    except OSError:
        return True
    return False


def path_is_link(path: str) -> bool:
    try:
        if os.path.islink(path):
            return True
        if IS_WIN:
            st = os.lstat(path)
            return bool(getattr(st, "st_file_attributes", 0) & _REPARSE)
    except OSError:
        return False
    return False


def dir_size(path: str, cancel=None) -> tuple[int, int, float]:
    """Return (bytes, file_count, newest_mtime) without following links."""
    total = files = 0
    newest = 0.0
    stack = [path]
    while stack:
        if cancel is not None and cancel.is_set():
            break
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for e in it:
                    try:
                        if is_link(e):
                            continue
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            st = e.stat(follow_symlinks=False)
                            total += st.st_size
                            files += 1
                            if st.st_mtime > newest:
                                newest = st.st_mtime
                    except OSError:
                        continue
        except OSError:
            continue
    return total, files, newest


def entry_size(path: str, cancel=None) -> tuple[int, int, float]:
    """Size of a file or folder."""
    try:
        if path_is_link(path):
            return 0, 0, 0.0
        if os.path.isdir(path):
            return dir_size(path, cancel)
        st = os.stat(path)
        return st.st_size, 1, st.st_mtime
    except OSError:
        return 0, 0, 0.0


def fmt_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024:
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.2f} TB"


def parse_size(text: str) -> int:
    """'1.5GB' / '512 MB' / '0B' / '12.3kB' -> bytes (docker style, 1000-based)."""
    m = re.match(r"\s*([\d.]+)\s*([kKmMgGtT]?)i?[bB]", text or "")
    if not m:
        return 0
    mult = {"": 1, "k": 1e3, "m": 1e6, "g": 1e9, "t": 1e12}[m.group(2).lower()]
    return int(float(m.group(1)) * mult)


def version_key(name: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", name)) or (0,)


def product_key(name: str) -> str:
    """'IntelliJIdea2023.2' -> 'intellijidea', '34.0.0' -> ''."""
    return re.sub(r"[\d._\-\s]+.*$", "", name).lower() if re.search(r"\d", name) else name.lower()


def running_process_names() -> set[str]:
    """Lower-case names of running executables (without .exe)."""
    names: set[str] = set()
    try:
        if IS_WIN:
            out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True,
                                 text=True, timeout=10, creationflags=NO_WINDOW).stdout
            for line in out.splitlines():
                n = line.split('","')[0].strip('"').lower()
                names.add(n[:-4] if n.endswith(".exe") else n)
        else:
            out = subprocess.run(["ps", "-A", "-o", "comm="], capture_output=True,
                                 text=True, timeout=10).stdout
            names = {os.path.basename(l.strip()).lower() for l in out.splitlines() if l.strip()}
    except (OSError, subprocess.SubprocessError):
        pass
    return names


def known_user_folders() -> list[str]:
    """Desktop and Documents, honoring Windows folder redirection."""
    home = Path.home()
    found = [home / "Desktop", home / "Documents"]
    if IS_WIN:
        try:
            import winreg
            key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                for val in ("Desktop", "Personal"):
                    try:
                        found.append(Path(winreg.QueryValueEx(k, val)[0]))
                    except OSError:
                        pass
        except OSError:
            pass
    out: list[str] = []
    for p in found:
        s = os.path.normpath(str(p))
        if os.path.isdir(s) and s not in out:
            out.append(s)
    return out


def app_data_dir() -> str:
    override = os.environ.get("DEVSWEEP_DATA")
    if override:
        os.makedirs(override, exist_ok=True)
        return override
    base = path_vars()["local"] if IS_WIN else os.path.join(str(Path.home()), ".devsweep")
    d = os.path.join(base, "DevSweep") if IS_WIN else base
    os.makedirs(d, exist_ok=True)
    return d


def create_desktop_shortcut(name: str = "DevSweep") -> tuple[bool, str]:
    """Put a DevSweep shortcut on the user's Desktop (Windows)."""
    if not IS_WIN:
        return False, _("Kısayol oluşturma şimdilik sadece Windows'ta var.")
    if getattr(sys, "frozen", False):
        target, args, workdir = sys.executable, "", os.path.dirname(sys.executable)
        icon = sys.executable
    else:
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        target = pyw if os.path.exists(pyw) else sys.executable
        args = "-m devsweep"
        workdir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")
    script = (
        "$d=[Environment]::GetFolderPath('Desktop');"
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d ($env:DS_NAME + '.lnk')));"
        "$s.TargetPath=$env:DS_TARGET;$s.Arguments=$env:DS_ARGS;$s.WorkingDirectory=$env:DS_DIR;"
        "$s.IconLocation=$env:DS_ICON;$s.Description='Yazilimci disk temizleyici';$s.Save();"
        "Join-Path $d ($env:DS_NAME + '.lnk')"
    )
    env = dict(os.environ, DS_NAME=name, DS_TARGET=target, DS_ARGS=args, DS_DIR=workdir, DS_ICON=icon)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], env=env,
                           capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    if r.returncode != 0:
        return False, (r.stderr or _("bilinmeyen hata")).strip().splitlines()[-1]
    return True, r.stdout.strip()
