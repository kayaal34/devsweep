"""Delete selected items safely and keep a log of everything removed."""
from __future__ import annotations
from .i18n import _

import json
import os
import shutil
import stat
import subprocess
import time
from dataclasses import dataclass, field

from .scanner import Item, dedupe_paths
from .utils import NO_WINDOW, app_data_dir, entry_size, path_is_link, path_vars

# Never delete these, whatever a rule or a user selection says.
def _protected() -> set[str]:
    v = path_vars()
    roots = {v["home"], v["local"], v["roaming"], v["temp"], v["windir"],
             os.path.join(v["home"], "Desktop"), os.path.join(v["home"], "Documents"),
             os.path.abspath(os.sep)}
    for env in ("ProgramFiles", "ProgramFiles(x86)", "ProgramData", "SystemRoot", "SystemDrive"):
        if os.environ.get(env):
            roots.add(os.environ[env])
    return {os.path.normcase(os.path.normpath(r)) for r in roots if r}


@dataclass
class CleanResult:
    freed: int = 0
    deleted_files: int = 0
    skipped_files: int = 0
    errors: list[str] = field(default_factory=list)
    log_path: str = ""
    to_trash: bool = False


class _Deleter:
    def __init__(self, result: CleanResult, cancel=None, progress=None):
        self.r = result
        self.cancel = cancel
        self.progress = progress

    def _remove_file(self, path: str, size: int) -> None:
        try:
            os.remove(path)
        except PermissionError:
            try:  # read-only files (git objects, Go module cache)
                os.chmod(path, stat.S_IWRITE)
                os.remove(path)
            except OSError:
                self.r.skipped_files += 1
                return
        except FileNotFoundError:
            return
        except OSError:
            self.r.skipped_files += 1
            return
        self.r.freed += size
        self.r.deleted_files += 1
        if self.progress and self.r.deleted_files % 500 == 0:
            self.progress(self.r.freed)

    def _remove_link(self, path: str) -> None:
        # Remove the link itself, never what it points to.
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                os.rmdir(path)      # Windows junction
            else:
                os.unlink(path)
        except OSError:
            self.r.skipped_files += 1

    def remove_tree(self, path: str) -> None:
        if self.cancel is not None and self.cancel.is_set():
            return
        if path_is_link(path):
            self._remove_link(path)
            return
        if not os.path.isdir(path):
            try:
                size = os.stat(path).st_size
            except OSError:
                return
            self._remove_file(path, size)
            return
        try:
            with os.scandir(path) as it:
                entries = list(it)
        except OSError:
            self.r.skipped_files += 1
            return
        for e in entries:
            if self.cancel is not None and self.cancel.is_set():
                return
            try:
                if path_is_link(e.path):
                    self._remove_link(e.path)
                elif e.is_dir(follow_symlinks=False):
                    self.remove_tree(e.path)
                else:
                    self._remove_file(e.path, e.stat(follow_symlinks=False).st_size)
            except OSError:
                self.r.skipped_files += 1
        try:
            os.rmdir(path)
        except OSError:
            try:
                os.chmod(path, stat.S_IWRITE)
                os.rmdir(path)
            except OSError:
                pass  # not empty because something was locked: fine


def _targets(item: Item) -> list[str]:
    """Concrete paths to delete for an item."""
    if not item.contents_only:
        return list(item.paths)
    cutoff = time.time() - item.min_age_hours * 3600
    out = []
    for p in item.paths:
        try:
            with os.scandir(p) as it:
                for e in it:
                    try:
                        if e.stat(follow_symlinks=False).st_mtime <= cutoff:
                            out.append(e.path)
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def docker_prune() -> tuple[bool, str]:
    exe = shutil.which("docker")
    if not exe:
        return False, _("docker bulunamadı")
    try:
        r = subprocess.run([exe, "system", "prune", "-a", "-f"], capture_output=True,
                           text=True, timeout=1800, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    lines = (r.stdout or r.stderr or "").strip().splitlines()
    return r.returncode == 0, lines[-1] if lines else ""


def clean(items: list[Item], to_trash: bool = False, dry_run: bool = False,
          progress=None, cancel=None) -> CleanResult:
    """Delete the selected items.

    progress(done_items, total_items, current_item, freed_bytes)
    """
    result = CleanResult(to_trash=to_trash)
    protected = _protected()
    chosen = [i for i in items if i.selected]
    # Remove nested duplicates (e.g. a JetBrains version folder AND its caches).
    all_paths = dedupe_paths([p for i in chosen if i.kind == "path" for p in _targets(i)])
    keep = set(all_paths)

    log_entries: list[dict] = []
    deleter = _Deleter(result, cancel,
                       (lambda freed: progress(done, len(chosen), cur, freed)) if progress else None)
    done = 0
    for cur in chosen:
        if cancel is not None and cancel.is_set():
            break
        if progress:
            progress(done, len(chosen), cur, result.freed)
        if cur.kind == "recyclebin":
            from .files import empty_recycle_bin
            ok, msg = (True, "") if dry_run else empty_recycle_bin()
            if ok:
                result.freed += cur.size
            else:
                result.errors.append(_("Geri Dönüşüm Kutusu") + f": {msg}")
            log_entries.append({"item": cur.id, "recycle_bin": True})
        elif cur.kind == "docker":
            if dry_run:
                result.freed += cur.size
            else:
                ok, msg = docker_prune()
                if ok:
                    result.freed += cur.size
                else:
                    result.errors.append(f"Docker: {msg}")
            log_entries.append({"item": cur.id, "docker": True})
        else:
            for p in _targets(cur):
                if p not in keep:
                    continue
                keep.discard(p)
                if os.path.normcase(os.path.normpath(p)) in protected:
                    result.errors.append(_("Korumalı klasör atlandı: {p}").format(p=p))
                    continue
                if dry_run:
                    result.freed += entry_size(p)[0]
                    log_entries.append({"item": cur.id, "path": p, "dry_run": True})
                    continue
                if to_trash:
                    try:
                        from send2trash import send2trash
                        size = entry_size(p)[0]
                        send2trash(p)
                        result.freed += size
                    except Exception as e:  # noqa: BLE001 - report any trash failure
                        result.errors.append(f"{p}: {e}")
                        continue
                else:
                    deleter.remove_tree(p)
                log_entries.append({"item": cur.id, "path": p})
        done += 1
    if progress:
        progress(done, len(chosen), None, result.freed)

    if not dry_run:
        log_dir = os.path.join(app_data_dir(), "logs")
        os.makedirs(log_dir, exist_ok=True)
        result.log_path = os.path.join(log_dir, time.strftime("clean-%Y%m%d-%H%M%S.json"))
        with open(result.log_path, "w", encoding="utf-8") as f:
            json.dump({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "to_trash": to_trash,
                       "freed_bytes": result.freed, "deleted_files": result.deleted_files,
                       "skipped_files": result.skipped_files, "errors": result.errors,
                       "removed": log_entries}, f, ensure_ascii=False, indent=1)
    return result
