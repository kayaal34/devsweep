"""Self-update from GitHub Releases.

check() asks the GitHub API for the latest release. download() fetches the new
DevSweep.exe next to the running one (as DevSweep.exe.new) and verifies it.
install() starts a hidden helper that waits for DevSweep to exit, swaps the
files and optionally starts the new version. Only the packaged Windows .exe can
replace itself; running from source just points to the release page.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from dataclasses import dataclass

from . import __version__
from .i18n import _

REPO = "kayaal34/devsweep"
API = os.environ.get("DEVSWEEP_UPDATE_URL") or f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = "DevSweep.exe"
HEADERS = {"User-Agent": "DevSweep-updater", "Accept": "application/vnd.github+json"}


@dataclass
class Release:
    version: str          # "0.3.0"
    notes: str
    page: str             # html_url
    url: str = ""         # exe download url
    size: int = 0
    sha256: str = ""


def parse_version(text: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", text.split("-")[0])
    return tuple(int(n) for n in nums[:3]) or (0,)


def is_newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def can_self_update() -> bool:
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def check(timeout: float = 8) -> Release | None:
    """Return the latest release if it is newer than this build, else None."""
    req = urllib.request.Request(API, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    if data.get("draft") or data.get("prerelease"):
        return None
    rel = Release(version=str(data.get("tag_name", "")).lstrip("vV"), notes=data.get("body") or "",
                  page=data.get("html_url") or f"https://github.com/{REPO}/releases/latest")
    for a in data.get("assets", []):
        if a.get("name") == ASSET:
            rel.url = a.get("browser_download_url", "")
            rel.size = int(a.get("size") or 0)
            digest = a.get("digest") or ""
            if digest.startswith("sha256:"):
                rel.sha256 = digest[7:].lower()
    return rel if is_newer(rel.version) else None


def download(rel: Release, progress=None) -> str:
    """Download the new exe next to the current one; return its path."""
    if not rel.url:
        raise RuntimeError(_("Bu sürümde indirilebilir dosya yok."))
    target = sys.executable + ".new"
    h = hashlib.sha256()
    done = 0
    req = urllib.request.Request(rel.url, headers={"User-Agent": HEADERS["User-Agent"]})
    try:
        with urllib.request.urlopen(req, timeout=30) as r, open(target, "wb") as f:
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if progress and rel.size:
                    progress(done / rel.size)
        if rel.size and done != rel.size:
            raise RuntimeError(_("İndirme yarım kaldı."))
        if rel.sha256 and h.hexdigest() != rel.sha256:
            raise RuntimeError(_("İndirilen dosya doğrulanamadı."))
    except BaseException:
        try:
            os.remove(target)
        except OSError:
            pass
        raise
    return target


_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
foreach ($p in $env:DS_PIDS.Split(',')) {
  $proc = Get-Process -Id ([int]$p)
  if ($proc -and $proc.Path -eq $env:DS_EXE) { Wait-Process -Id ([int]$p) -Timeout 60 }
}
for ($i = 0; $i -lt 30; $i++) {
  try { Move-Item -LiteralPath $env:DS_NEW -Destination $env:DS_EXE -Force -ErrorAction Stop; break }
  catch { Start-Sleep -Seconds 1 }
}
if ($env:DS_RESTART -eq '1') { Start-Process -FilePath $env:DS_EXE }
"""


def install(new_path: str, restart: bool) -> None:
    """Swap in the downloaded exe once this process (and its launcher) exit."""
    pids = {os.getpid()}
    try:
        pids.add(os.getppid())  # the PyInstaller onefile launcher keeps the exe locked
    except (AttributeError, OSError):
        pass
    env = dict(os.environ, DS_PIDS=",".join(map(str, pids)), DS_NEW=new_path, DS_EXE=sys.executable,
               DS_RESTART="1" if restart else "0", PYINSTALLER_RESET_ENVIRONMENT="1")
    subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
                      "-Command", _SCRIPT], env=env, close_fds=True,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def cleanup_leftover() -> None:
    """Remove a stale .new file from an update that never got installed."""
    if can_self_update():
        try:
            os.remove(sys.executable + ".new")
        except OSError:
            pass
