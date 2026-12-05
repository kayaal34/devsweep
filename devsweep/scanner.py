"""Turn rules into concrete items on this machine and measure them."""
from __future__ import annotations
from .i18n import _

import fnmatch
import glob
import json
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from . import rules as R
from .utils import (NO_WINDOW, OS_KEY, entry_size, expand, path_is_link, path_vars,
                    parse_size, product_key, version_key)


@dataclass
class Item:
    id: str
    category: str
    name: str
    risk: str
    description: str
    paths: list[str]
    kind: str = "path"            # "path" | "docker"
    size: int = 0
    files: int = 0
    last_modified: float = 0.0    # newest file inside (0 = unknown)
    note: str = ""                # extra warning shown in the UI
    contents_only: bool = False
    min_age_hours: float = 0
    process_hint: str = ""
    selected: bool = False
    path_sizes: dict = field(default_factory=dict)
    extra: dict = field(default_factory=dict)

    @property
    def display_path(self) -> str:
        if not self.paths:
            return ""
        home = os.path.expanduser("~")
        p = self.paths[0]
        if os.path.normcase(p).startswith(os.path.normcase(home) + os.sep):
            p = "~" + p[len(home):]
        return p + (f"  (+{len(self.paths) - 1})" if len(self.paths) > 1 else "")


def _matches(template: str, variables: dict[str, str]) -> list[str]:
    pattern = expand(template, variables)
    if any(c in pattern for c in "*?["):
        found = glob.glob(pattern)
    else:
        found = [pattern] if os.path.exists(pattern) else []
    return sorted(os.path.normpath(p) for p in found if not path_is_link(p))


def _base_item(rule: R.Rule, item_id: str, name: str, paths: list[str]) -> Item:
    return Item(id=item_id, category=rule.category, name=name, risk=rule.risk,
                description=rule.description, paths=paths,
                contents_only=rule.contents_only, min_age_hours=rule.min_age_hours,
                process_hint=rule.process_hint)


def expand_rule(rule: R.Rule, variables: dict[str, str] | None = None) -> list[Item]:
    """Find what a rule points at on this machine (no sizes yet)."""
    variables = variables or path_vars()
    templates = getattr(rule, OS_KEY)
    matches: list[str] = []
    for t in templates:
        if "{windir}" in t and not variables.get("windir"):
            continue
        for m in _matches(t, variables):
            if m not in matches:
                matches.append(m)
    if not matches:
        return []

    def with_companion(p: str) -> list[str]:
        if rule.companion_ext:
            c = os.path.splitext(p)[0] + rule.companion_ext
            if os.path.isfile(c):
                return [p, c]
        return [p]

    if rule.itemize == "none":
        return [_base_item(rule, rule.id, rule.name, [p for m in matches for p in with_companion(m)])]

    if rule.itemize == "match":
        return [_base_item(rule, f"{rule.id}:{m}", f"{rule.name} › {_pretty(m)}", with_companion(m))
                for m in matches]

    # itemize == "children"
    children: list[str] = []
    for m in matches:
        if not os.path.isdir(m):
            continue
        try:
            with os.scandir(m) as it:
                for e in it:
                    if not e.is_dir(follow_symlinks=False) or path_is_link(e.path):
                        continue
                    if rule.child_glob and not any(fnmatch.fnmatch(e.name.lower(), g.lower())
                                                   for g in rule.child_glob):
                        continue
                    children.append(e.path)
        except OSError:
            continue
    items = [_base_item(rule, f"{rule.id}:{c}", f"{rule.name} › {os.path.basename(c)}", [c])
             for c in sorted(children)]
    if rule.mark_latest:
        newest: dict[str, Item] = {}
        for it in items:
            name = os.path.basename(it.paths[0])
            key = product_key(name)
            cur = newest.get(key)
            if cur is None or version_key(name) > version_key(os.path.basename(cur.paths[0])):
                newest[key] = it
        for it in newest.values():
            it.risk = R.RISKY
            it.note = _("En güncel sürüm: muhtemelen kullanıyorsun.")
    return items


def _pretty(path: str) -> str:
    name = os.path.basename(path)
    if name.startswith(("models--", "datasets--")):
        return name.split("--", 1)[1].replace("--", "/")
    return os.path.splitext(name)[0] if name.endswith(".avd") else name


def measure(item: Item, cancel=None) -> Item:
    """Fill size / files / last_modified. Honors contents_only + min_age."""
    total = files = 0
    newest = 0.0
    cutoff = time.time() - item.min_age_hours * 3600
    for p in item.paths:
        before = total
        if item.contents_only:
            try:
                with os.scandir(p) as it:
                    entries = list(it)
            except OSError:
                continue
            for e in entries:
                try:
                    if e.stat(follow_symlinks=False).st_mtime > cutoff:
                        continue
                except OSError:
                    continue
                s, f, n = entry_size(e.path, cancel)
                total += s
                files += f
                newest = max(newest, n)
        else:
            s, f, n = entry_size(p, cancel)
            total += s
            files += f
            newest = max(newest, n)
        item.path_sizes[p] = total - before
    item.size, item.files = total, files
    if item.category != "projects":  # projects keep their own activity date
        item.last_modified = newest
    return item


# ------------------------------------------------------------------ docker
def docker_item() -> Item | None:
    exe = shutil.which("docker")
    if not exe:
        return None
    r = R.DOCKER_RULE
    item = Item(id=r.id, category=r.category, name=r.name, risk=r.risk,
                description=r.description, paths=[], kind="docker")
    try:
        out = subprocess.run([exe, "system", "df", "--format", "{{json .}}"],
                             capture_output=True, text=True, timeout=20,
                             creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        out = None
    if out is None or out.returncode != 0:
        item.note = _("Docker kurulu ama çalışmıyor. Docker Desktop'ı açıp tekrar tara.")
        return item
    for line in out.stdout.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("Type", "").lower().startswith("local volumes"):
            continue  # we never prune volumes
        item.size += parse_size(row.get("Reclaimable", ""))
    return item


# ------------------------------------------------------------------- scan
def collect_items(include_docker: bool = True) -> list[Item]:
    variables = path_vars()
    items: list[Item] = []
    for rule in R.RULES:
        items.extend(expand_rule(rule, variables))
    if include_docker:
        d = docker_item()
        if d:
            items.append(d)
    return items


def measure_all(items: list[Item], progress=None, cancel=None, workers: int = 8) -> list[Item]:
    todo = [i for i in items if i.kind == "path"]
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(measure, i, cancel): i for i in todo}
        for f in as_completed(futures):
            done += 1
            if progress:
                progress(done, len(todo), futures[f])
    return items


def apply_default_selection(items: list[Item]) -> None:
    """Pre-select only safe caches."""
    for i in items:
        i.selected = i.risk == R.SAFE and i.size > 0 and i.category != "projects"


def dedupe_paths(paths: list[str]) -> list[str]:
    """Drop paths that live inside another path in the list."""
    norm = sorted({os.path.normcase(os.path.abspath(p)): p for p in paths}.items())
    out: list[tuple[str, str]] = []
    for key, p in norm:
        if out and (key == out[-1][0] or key.startswith(out[-1][0].rstrip("\\/") + os.sep)):
            continue
        out.append((key, p))
    return [p for _, p in out]


def selected_total(items: list[Item]) -> int:
    """Total of selected items; nested overlaps are counted once."""
    sel = [i for i in items if i.selected]
    plain = [i for i in sel if i.kind == "path" and not i.contents_only]
    total = sum(i.size for i in sel if i.kind != "path" or i.contents_only)
    keep = set(dedupe_paths([p for i in plain for p in i.paths]))
    for i in plain:
        if all(p in keep for p in i.paths):
            total += i.size
        else:
            # Only part of this item is unique; count its non-overlapped paths.
            total += sum(i.path_sizes.get(p, 0) for p in i.paths if p in keep)
    return total
