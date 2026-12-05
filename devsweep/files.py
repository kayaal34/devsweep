"""Large files and old installers in the user's own folders, plus the Recycle Bin."""
from __future__ import annotations
from .i18n import _

import os
import time

from . import rules as R
from .scanner import Item
from .utils import IS_WIN, is_link, known_user_folders

INSTALLER_EXT = {".exe", ".msi", ".msix", ".iso", ".dmg", ".pkg", ".deb", ".rpm", ".apk",
                 ".zip", ".rar", ".7z", ".tar", ".gz", ".xz"}
SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "appdata", "library", "$recycle.bin"}


def user_folders() -> dict[str, str]:
    home = os.path.expanduser("~")
    folders = {"Downloads": os.path.join(home, "Downloads"), "Videos": os.path.join(home, "Videos"),
               "Movies": os.path.join(home, "Movies")}
    if IS_WIN:
        try:
            import winreg
            key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                dl = winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0]
                folders["Downloads"] = dl
        except OSError:
            pass
    for p in known_user_folders():
        folders.setdefault(os.path.basename(p), p)
    return {k: v for k, v in folders.items() if os.path.isdir(v)}


def find_files(large_mb: int = 500, old_download_days: int = 30, cancel=None) -> list[Item]:
    now = time.time()
    found: dict[str, Item] = {}
    folders = user_folders()
    downloads = os.path.normcase(folders.get("Downloads", ""))
    for label, root in folders.items():
        stack = [(root, 0)]
        while stack:
            if cancel is not None and cancel.is_set():
                break
            cur, depth = stack.pop()
            try:
                with os.scandir(cur) as it:
                    entries = list(it)
            except OSError:
                continue
            in_downloads = downloads and os.path.normcase(cur).startswith(downloads)
            for e in entries:
                try:
                    if is_link(e):
                        continue
                    if e.is_dir(follow_symlinks=False):
                        if depth < 5 and e.name.lower() not in SKIP_DIRS and not e.name.startswith("."):
                            stack.append((e.path, depth + 1))
                        continue
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                ext = os.path.splitext(e.name)[1].lower()
                age_days = (now - st.st_mtime) / 86400
                big = st.st_size >= large_mb * 1024 * 1024
                old_installer = (in_downloads and ext in INSTALLER_EXT and age_days >= old_download_days
                                 and st.st_size >= 1024 * 1024)
                if not (big or old_installer) or e.path in found:
                    continue
                if old_installer:
                    desc = _("İndirilenler'de {d} gündür duran kurulum / arşiv dosyası. "
                              "Programı kurduysan genelde artık gerekmez.").format(d=int(age_days))
                    risk = R.CAUTION
                else:
                    desc = _("Büyük dosya ({label} klasöründe). Kişisel olabilir; açıp kontrol et.").format(label=label)
                    risk = R.RISKY
                found[e.path] = Item(id=f"file:{e.path}", category="files", name=e.name, risk=risk,
                                     description=desc, paths=[e.path], size=st.st_size, files=1,
                                     last_modified=st.st_mtime, path_sizes={e.path: st.st_size})
    return list(found.values())


# ------------------------------------------------------------- recycle bin
def recycle_bin_item() -> Item | None:
    if not IS_WIN:
        return None
    import ctypes
    from ctypes import wintypes

    class SHQUERYRBINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_int64), ("i64NumItems", ctypes.c_int64)]

    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(info)
    if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) != 0:
        return None
    return Item(id="recyclebin", category="system", name=_("Geri Dönüşüm Kutusu"), risk=R.CAUTION,
                description=_("Daha önce sildiğin {n} öğe. Boşaltınca geri alınamaz.").format(n=info.i64NumItems),
                paths=[], kind="recyclebin", size=info.i64Size, files=info.i64NumItems)


def empty_recycle_bin() -> tuple[bool, str]:
    if not IS_WIN:
        return False, _("Sadece Windows")
    import ctypes
    # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
    rc = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x1 | 0x2 | 0x4)
    return rc in (0, -2147418113), "" if rc == 0 else _("kod {rc}").format(rc=rc)
