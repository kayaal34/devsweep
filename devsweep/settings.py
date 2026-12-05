"""User settings and the ignore list, stored as JSON next to the logs."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field

from .utils import app_data_dir


@dataclass
class Settings:
    theme: str = "system"                 # system | dark | light
    lang: str = "auto"                    # auto | tr | en (applied on restart)
    check_updates: bool = True            # look for a new release at startup
    auto_update: bool = True              # download + install it without asking
    to_trash: bool = False                # default delete mode
    preselect_safe: bool = True           # tick Safe items after a scan
    scan_projects: bool = True
    scan_programs: bool = True
    scan_large_files: bool = True
    extra_roots: list[str] = field(default_factory=list)   # more folders to search for projects
    ignored: list[str] = field(default_factory=list)       # item ids or folders never shown
    large_file_mb: int = 500              # "large file" threshold
    old_download_days: int = 30           # installers in Downloads older than this
    temp_min_age_hours: int = 24
    welcomed: bool = False                # first-run tour shown

    @staticmethod
    def path() -> str:
        return os.path.join(app_data_dir(), "settings.json")

    @classmethod
    def load(cls) -> "Settings":
        try:
            with open(cls.path(), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return cls()
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        try:
            return cls(**known)
        except TypeError:
            return cls()

    def save(self) -> None:
        with open(self.path(), "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=1)

    def is_ignored(self, item) -> bool:
        if item.id in self.ignored:
            return True
        for p in item.paths:
            np = os.path.normcase(os.path.normpath(p))
            for ig in self.ignored:
                if ":" not in ig[:3] and not ig.startswith(("/", "\\")):
                    continue  # an id, not a folder
                ni = os.path.normcase(os.path.normpath(ig))
                if np == ni or np.startswith(ni.rstrip("\\/") + os.sep):
                    return True
        return False


def history() -> list[dict]:
    """Past cleanups from the log files, newest first."""
    log_dir = os.path.join(app_data_dir(), "logs")
    out = []
    try:
        names = sorted(os.listdir(log_dir), reverse=True)
    except OSError:
        return out
    for n in names:
        if not n.endswith(".json"):
            continue
        try:
            with open(os.path.join(log_dir, n), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        out.append({"time": d.get("time", n), "freed": d.get("freed_bytes", 0),
                    "files": d.get("deleted_files", 0), "items": len({e.get("item") for e in d.get("removed", [])}),
                    "to_trash": d.get("to_trash", False), "file": os.path.join(log_dir, n)})
    return out
