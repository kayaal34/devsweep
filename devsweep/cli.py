"""Command line: `devsweep scan`, `devsweep clean`. No arguments opens the GUI."""
from __future__ import annotations
from .i18n import _

import argparse
import json
import sys

from . import __version__
from . import rules as R
from .cleaner import clean
from .projects import days_since, find_artifacts
from .scanner import collect_items, measure_all, selected_total
from .utils import fmt_size


def _scan(projects: bool, roots: list[str] | None):
    items = collect_items()
    if projects:
        items += find_artifacts(roots)
    measure_all(items)
    return [i for i in items if i.size > 0]


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(prog="devsweep", description=_("Yazılımcı disk temizleyici"))
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("scan", help=_("Temizlenebilir alanı listele (hiçbir şey silmez)"))
    s.add_argument("--json", action="store_true", help=_("JSON çıktı"))
    s.add_argument("--no-projects", action="store_true", help=_("Proje artıklarını tarama"))
    s.add_argument("--root", action="append", help=_("Projeleri sadece bu klasörde ara (tekrar edilebilir)"))
    c = sub.add_parser("clean", help=_("Seçilenleri temizle"))
    c.add_argument("--safe", action="store_true", help=_("Tüm 'Güvenli' önbellekleri seç"))
    c.add_argument("--id", action="append", default=[], help=_("Silinecek öğe kimliği (scan --json'dan)"))
    c.add_argument("--old-projects", type=int, metavar=_("GÜN"),
                   help=_("Bu kadar gündür dokunulmamış projelerin artıklarını seç"))
    c.add_argument("--root", action="append")
    c.add_argument("--trash", action="store_true", help=_("Geri Dönüşüm Kutusu'na taşı"))
    c.add_argument("--dry-run", action="store_true", help=_("Silmeden ne olacağını göster"))
    c.add_argument("-y", "--yes", action="store_true", help=_("Onay sorma"))
    args = p.parse_args(argv)

    if args.cmd is None:
        from .gui import main as gui_main
        gui_main()
        return 0

    if args.cmd == "scan":
        items = _scan(not args.no_projects, args.root)
        if args.json:
            print(json.dumps([{"id": i.id, "name": i.name, "category": i.category, "risk": i.risk,
                               "size": i.size, "paths": i.paths} for i in items],
                             ensure_ascii=False, indent=1))
            return 0
        cats = dict(R.CATEGORIES)
        for key in cats:
            group = sorted((i for i in items if i.category == key), key=lambda i: -i.size)
            if not group:
                continue
            print(f"\n== {cats[key]}  ({fmt_size(sum(i.size for i in group))})")
            for i in group:
                print(f"  {fmt_size(i.size):>10}  {i.risk:<7}  {i.name}")
        print(f"\n{_('Toplam')}: {fmt_size(sum(i.size for i in items))}")
        return 0

    # clean
    want_projects = bool(args.old_projects) or any(x.startswith("proj:") for x in args.id)
    items = _scan(want_projects, args.root)
    for i in items:
        i.selected = (i.id in args.id
                      or (args.safe and i.risk == R.SAFE and i.category != "projects")
                      or (args.old_projects is not None and i.category == "projects"
                          and (days_since(i.last_modified) or 0) >= args.old_projects))
    chosen = [i for i in items if i.selected]
    if not chosen:
        print(_("Seçili öğe yok. --safe, --id veya --old-projects kullan."))
        return 1
    for i in chosen:
        print(f"  {fmt_size(i.size):>10}  {i.risk:<7}  {i.name}")
    print(f"{_('Toplam')}: {fmt_size(selected_total(items))}")
    if not (args.yes or args.dry_run):
        if input(_("Silinsin mi? [e/H] ")).strip().lower() not in ("e", "evet", "y", "yes"):
            print(_("Vazgeçildi."))
            return 1
    r = clean(items, to_trash=args.trash, dry_run=args.dry_run)
    verb = _("silinecekti (deneme)") if args.dry_run else _("boşaltıldı")
    print(f"{fmt_size(r.freed)} {verb}. " + _("Atlanan dosya: {n}").format(n=r.skipped_files))
    for e in r.errors:
        print("  !", e)
    if r.log_path:
        print(_("Kayıt:"), r.log_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
