"""DevSweep desktop window (CustomTkinter)."""
from __future__ import annotations
from .i18n import _

import math
import os
import queue
import random
import shutil
import sys
import subprocess
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog

import customtkinter as ctk

from . import __version__
from . import rules as R
from .i18n import LANG, LANGUAGES
from . import updater
from .apps import find_programs, open_windows_apps_settings, run_uninstaller
from .cleaner import clean
from .files import find_files, recycle_bin_item
from .projects import days_since, default_roots, find_artifacts
from .scanner import Item, apply_default_selection, collect_items, measure, measure_all, selected_total
from .settings import Settings, history
from .utils import IS_MAC, IS_WIN, app_data_dir, create_desktop_shortcut, fmt_size, running_process_names

REPO_URL = "https://github.com/kayaal34/devsweep"
THEMES = {_("Sistem"): "system", _("Koyu"): "dark", _("Açık"): "light"}

RISK_STYLE = {
    R.SAFE: (_("Güvenli"), "#2e9e5b"),
    R.CAUTION: (_("Dikkat"), "#c98a12"),
    R.RISKY: (_("Riskli"), "#d64545"),
}
RISK_FILTER = {_("Tümü"): None, _("Güvenli"): R.SAFE, _("Dikkat"): R.CAUTION, _("Riskli"): R.RISKY}
AGE_FILTER = {_("Tüm zamanlar"): 0, _("30+ gün kullanılmayan"): 30, _("90+ gün kullanılmayan"): 90,
              _("6+ ay kullanılmayan"): 180, _("1+ yıl kullanılmayan"): 365}
SORTS = [_("Boyuta göre"), _("En eskiden yeniye"), _("İsme göre")]
MIN_VISIBLE = 1024 * 1024  # hide items under 1 MB unless asked
ACCENT = "#3b82f6"
GREEN = "#2e9e5b"
RED = "#d64545"
AMBER = "#c98a12"
MUTED = ("gray40", "gray65")
SELECTED_BG = ("gray80", "gray25")
CONFETTI = ["#3b82f6", "#8b5cf6", "#fde047", "#2e9e5b", "#f472b6", "#f97316"]


def load_logo(subsample: int):
    png = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png")
    try:
        return tk.PhotoImage(file=png).subsample(subsample)
    except (tk.TclError, OSError):
        return None


def open_in_file_manager(path: str) -> None:
    target = path if os.path.isdir(path) else os.path.dirname(path)
    try:
        if IS_WIN:
            os.startfile(target)  # noqa: S606 - opens Explorer on a local folder
        elif IS_MAC:
            subprocess.Popen(["open", target])
        else:
            subprocess.Popen(["xdg-open", target])
    except OSError:
        pass


def ago(days: int | None) -> str:
    if days is None:
        return _("bilinmiyor")
    if days == 0:
        return _("bugün")
    if days < 60:
        return _("{n} gün önce").format(n=days)
    if days < 730:
        return _("{n} ay önce").format(n=days // 30)
    return _("{n} yıl önce").format(n=days // 365)


def idle_for(days: int) -> str:
    """'3 aydır' / 'for 3 months'."""
    if days < 60:
        return _("{n} gündür").format(n=days)
    if days < 730:
        return _("{n} aydır").format(n=days // 30)
    return _("{n} yıldır").format(n=days // 365)


def disk_root() -> str:
    return os.path.splitdrive(os.path.expanduser("~"))[0] + os.sep if IS_WIN else "/"


def disk_usage():
    try:
        return shutil.disk_usage(disk_root())
    except OSError:
        return None


def ease_out(t: float) -> float:
    return 1 - (1 - t) ** 3


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.settings = Settings.load()
        ctk.set_appearance_mode(self.settings.theme)
        ctk.set_default_color_theme("blue")
        self.title(f"DevSweep {__version__} · " + _("Yazılımcı disk temizleyici"))
        self.geometry("1220x800")
        self.minsize(1040, 660)
        icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")
        if IS_WIN and os.path.exists(icon):
            self.iconbitmap(icon)
            self.after(250, lambda: self.iconbitmap(icon))  # CTk resets it once on start

        self.items: list[Item] = []
        self.current_cat = R.CATEGORIES[0][0]
        self.busy = False
        self.session_freed = 0
        self.events: queue.Queue = queue.Queue()
        self.show_small = ctk.BooleanVar(value=False)
        self.use_trash = ctk.BooleanVar(value=self.settings.to_trash)
        self.risk_filter = ctk.StringVar(value=_("Tümü"))
        self.age_filter = ctk.StringVar(value=_("Tüm zamanlar"))
        self.sort_by = ctk.StringVar(value=SORTS[0])
        self.cat_buttons: dict[str, ctk.CTkButton] = {}
        self.cat_sizes: dict[str, ctk.CTkLabel] = {}
        self.row_vars: dict[str, ctk.BooleanVar] = {}
        self._search_job = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_header()
        self._build_sidebar()
        self._build_main()
        self._build_footer()
        self._update_disk()
        self.after(100, self._poll_events)
        self.after(300, self.start_scan)
        if not self.settings.welcomed:
            self.after(700, lambda: WelcomeDialog(self))
        self.pending_update: str | None = None   # downloaded exe waiting to be installed
        self.update_busy = False
        updater.cleanup_leftover()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        if self.settings.check_updates:
            self.after(5000, self.check_updates)

    # ---------------------------------------------------------------- layout
    def _build_header(self):
        h = ctk.CTkFrame(self, corner_radius=0, fg_color=("gray92", "gray14"))
        h.grid(row=0, column=0, columnspan=2, sticky="ew")
        h.grid_columnconfigure(1, weight=1)
        brand = ctk.CTkFrame(h, fg_color="transparent")
        brand.grid(row=0, column=0, padx=(16, 20), pady=10, sticky="w")
        self._logo = load_logo(9)
        if self._logo:
            self._logo_label = tk.Label(brand, image=self._logo, bd=0,
                                        bg=self._apply_appearance_mode(h.cget("fg_color")))
            self._logo_label.pack(side="left", padx=(0, 12))
        title = ctk.CTkFrame(brand, fg_color="transparent")
        title.pack(side="left")
        ctk.CTkLabel(title, text="DevSweep", font=ctk.CTkFont(size=24, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(title, text=_("Silecek bir şey bulamıyorsan muhtemelen halının altına bakmamışsındır. "
                                 "DevSweep bakar."), text_color=MUTED, wraplength=380, justify="left").pack(anchor="w")
        menu = ctk.CTkFrame(h, fg_color="transparent")
        menu.grid(row=0, column=1, padx=10, sticky="e")
        mb = dict(width=10, height=32, fg_color="transparent", border_width=1,
                  border_color=("gray70", "gray30"), text_color=("gray10", "gray90"),
                  hover_color=("gray80", "gray25"))
        self.update_btn = ctk.CTkButton(menu, text="⬆", width=10, height=32, fg_color=GREEN,
                                        hover_color="#25804a", command=self._update_clicked)
        self.update_rel = None
        ctk.CTkButton(menu, text=_("❔ Rehber"), command=lambda: WelcomeDialog(self), **mb).pack(side="left", padx=4)
        self.first_menu_btn = menu.winfo_children()[-1]
        ctk.CTkButton(menu, text=_("🕘 Geçmiş"), command=lambda: HistoryDialog(self), **mb).pack(side="left", padx=4)
        ctk.CTkButton(menu, text=_("⚙ Ayarlar"), command=lambda: SettingsDialog(self), **mb).pack(side="left", padx=4)
        ctk.CTkButton(menu, text=_("ℹ Hakkında"), command=lambda: AboutDialog(self), **mb).pack(side="left", padx=4)
        disk = ctk.CTkFrame(h, fg_color="transparent")
        disk.grid(row=0, column=2, padx=20, pady=12, sticky="e")
        self.disk_label = ctk.CTkLabel(disk, text="", font=ctk.CTkFont(size=13))
        self.disk_label.pack(anchor="e")
        self.disk_bar = ctk.CTkProgressBar(disk, width=200, height=10)
        self.disk_bar.pack(anchor="e", pady=(4, 0))

    def _build_sidebar(self):
        s = ctk.CTkFrame(self, width=280, corner_radius=0)
        s.grid(row=1, column=0, sticky="nsw")
        s.grid_propagate(False)
        self.sidebar_bg = s.cget("fg_color")
        self.scan_btn = ctk.CTkButton(s, text=_("Yeniden tara"), height=40,
                                      font=ctk.CTkFont(size=14, weight="bold"), command=self.start_scan)
        self.scan_btn.pack(fill="x", padx=14, pady=(16, 6))
        self.total_label = ctk.CTkLabel(s, text="", text_color=MUTED, justify="left")
        self.total_label.pack(anchor="w", padx=16)
        self.session_label = ctk.CTkLabel(s, text="", text_color=GREEN, justify="left",
                                          font=ctk.CTkFont(size=12, weight="bold"))
        self.session_label.pack(anchor="w", padx=16, pady=(0, 8))
        for key, title in R.CATEGORIES:
            b = ctk.CTkButton(s, text=title, anchor="w", height=38, fg_color="transparent",
                              text_color=("gray10", "gray90"), hover_color=("gray80", "gray25"),
                              command=lambda k=key: self.show_category(k))
            b.pack(fill="x", padx=8, pady=1)
            size = ctk.CTkLabel(b, text="", text_color=MUTED, fg_color="transparent",
                                font=ctk.CTkFont(size=12, weight="bold"))
            size.place(relx=1.0, rely=0.5, x=-10, anchor="e")
            size.bind("<Button-1>", lambda _e, k=key: self.show_category(k))
            self.cat_buttons[key] = b
            self.cat_sizes[key] = size
        legend = ctk.CTkFrame(s, fg_color="transparent")
        legend.pack(side="bottom", fill="x", padx=16, pady=14)
        for risk, text in ((R.SAFE, _("Güvenli: kendiliğinden yeniden oluşur")),
                           (R.CAUTION, _("Dikkat: yeniden indirilir, zaman alır")),
                           (R.RISKY, _("Riskli: veri içerebilir, kontrol et"))):
            row = ctk.CTkFrame(legend, fg_color="transparent")
            row.pack(anchor="w", pady=1)
            ctk.CTkLabel(row, text="●", text_color=RISK_STYLE[risk][1]).pack(side="left")
            ctk.CTkLabel(row, text=" " + text, font=ctk.CTkFont(size=11), text_color=MUTED).pack(side="left")

    def _build_main(self):
        m = ctk.CTkFrame(self, fg_color="transparent")
        m.grid(row=1, column=1, sticky="nsew", padx=(10, 14), pady=(10, 0))
        m.grid_columnconfigure(0, weight=1)
        m.grid_rowconfigure(4, weight=1)
        top = ctk.CTkFrame(m, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew")
        self.cat_title = ctk.CTkLabel(top, text="", font=ctk.CTkFont(size=18, weight="bold"))
        self.cat_title.pack(side="left")
        self.count_label = ctk.CTkLabel(top, text="", text_color=MUTED)
        self.count_label.pack(side="right")

        # --- "what is this?" card
        info = ctk.CTkFrame(m, fg_color=("#e8f0fe", "#1c2a3f"), corner_radius=10)
        info.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        info.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(info, text=_("Bu nedir?"), font=ctk.CTkFont(size=12, weight="bold"), text_color=ACCENT,
                     width=110, anchor="nw").grid(row=0, column=0, sticky="nw", padx=(12, 4), pady=(8, 2))
        self.info_what = ctk.CTkLabel(info, text="", anchor="w", justify="left", wraplength=780)
        self.info_what.grid(row=0, column=1, sticky="ew", padx=(0, 12), pady=(8, 2))
        ctk.CTkLabel(info, text=_("Silersen ne olur?"), font=ctk.CTkFont(size=12, weight="bold"), text_color=GREEN,
                     width=110, anchor="nw").grid(row=1, column=0, sticky="nw", padx=(12, 4), pady=(2, 8))
        self.info_after = ctk.CTkLabel(info, text="", anchor="w", justify="left", wraplength=780)
        self.info_after.grid(row=1, column=1, sticky="ew", padx=(0, 12), pady=(2, 8))
        info.bind("<Configure>", lambda e: (self.info_what.configure(wraplength=max(300, e.width - 160)),
                                            self.info_after.configure(wraplength=max(300, e.width - 160))))

        # --- filters
        filt = ctk.CTkFrame(m, fg_color=("gray88", "gray17"), corner_radius=10)
        filt.grid(row=2, column=0, sticky="ew", pady=(8, 4))
        self.search_entry = ctk.CTkEntry(filt, width=230, placeholder_text=_("Ara: isim veya klasör..."))
        self.search_entry.pack(side="left", padx=(10, 8), pady=8)
        self.search_entry.bind("<KeyRelease>", lambda _e: self._debounced_render())
        ctk.CTkSegmentedButton(filt, values=list(RISK_FILTER), variable=self.risk_filter,
                               command=lambda _v: self.render_rows()).pack(side="left", padx=6)
        ctk.CTkOptionMenu(filt, values=list(AGE_FILTER), variable=self.age_filter, width=190,
                          command=lambda _v: self.render_rows()).pack(side="left", padx=6)
        ctk.CTkOptionMenu(filt, values=SORTS, variable=self.sort_by, width=160,
                          command=lambda _v: self.render_rows()).pack(side="left", padx=6)
        ctk.CTkButton(filt, text=_("Sıfırla"), width=60, fg_color="transparent", border_width=1,
                      text_color=("gray10", "gray90"), command=self.reset_filters).pack(side="left", padx=6)

        # --- bulk actions
        self.bar = ctk.CTkFrame(m, fg_color="transparent")
        self.bar.grid(row=3, column=0, sticky="ew", pady=(2, 6))
        small = dict(height=28, width=10, fg_color=("gray85", "gray25"), text_color=("gray10", "gray90"),
                     hover_color=("gray75", "gray35"))
        self.bulk_buttons = [
            ctk.CTkButton(self.bar, text=_("Görünenlerin hepsini seç"), command=lambda: self._bulk("all"), **small),
            ctk.CTkButton(self.bar, text=_("Seçimi kaldır"), command=lambda: self._bulk("none"), **small),
            ctk.CTkButton(self.bar, text=_("Sadece güvenlileri seç"), command=lambda: self._bulk("safe"), **small),
        ]
        self.apps_hint = ctk.CTkLabel(self.bar, text=_("Programlar kendi kaldırıcılarıyla, tek tek kaldırılır. "
                                                     "Yaş filtresiyle uzun süredir açmadıklarını bul."),
                                      text_color=MUTED)
        self.apps_settings = ctk.CTkButton(self.bar, text=_("Windows Ayarlar'da aç"),
                                           command=open_windows_apps_settings, **small)
        self.small_switch = ctk.CTkSwitch(self.bar, text=_("1 MB altını da göster"), variable=self.show_small,
                                          command=self.render_rows)
        self.small_switch.pack(side="right")
        self.list_frame = ctk.CTkScrollableFrame(m, fg_color=("gray95", "gray12"))
        self.list_frame.grid(row=4, column=0, sticky="nsew")
        self.list_frame.grid_columnconfigure(1, weight=1)

    def _build_footer(self):
        f = ctk.CTkFrame(self, corner_radius=0, fg_color=("gray92", "gray14"))
        f.grid(row=2, column=0, columnspan=2, sticky="ew")
        f.grid_columnconfigure(0, weight=1)
        left = ctk.CTkFrame(f, fg_color="transparent")
        left.grid(row=0, column=0, sticky="ew", padx=16, pady=10)
        self.status = ctk.CTkLabel(left, text=_("Hazır"), anchor="w", text_color=MUTED)
        self.status.pack(fill="x")
        self.progress = ctk.CTkProgressBar(left, height=8)
        self.progress.pack(fill="x", pady=(4, 0))
        self.progress.set(0)
        right = ctk.CTkFrame(f, fg_color="transparent")
        right.grid(row=0, column=1, padx=16, pady=10)
        ctk.CTkSwitch(right, text=_("Geri Dönüşüm Kutusu'na gönder"), variable=self.use_trash).grid(
            row=0, column=0, padx=(0, 16))
        self.sel_label = ctk.CTkLabel(right, text="", font=ctk.CTkFont(size=14, weight="bold"))
        self.sel_label.grid(row=0, column=1, padx=(0, 16))
        self.clean_btn = ctk.CTkButton(right, text=_("Temizle"), width=140, height=40,
                                       fg_color=RED, hover_color="#b53636",
                                       font=ctk.CTkFont(size=15, weight="bold"), command=self.ask_clean)
        self.clean_btn.grid(row=0, column=2)

    # ------------------------------------------------------------ rendering
    def _update_disk(self, usage=None):
        u = usage or disk_usage()
        if not u:
            return
        self.disk_label.configure(text=_("{root}  {free} boş / {total}").format(root=disk_root(), free=fmt_size(u.free), total=fmt_size(u.total)))
        self.disk_bar.set(u.used / u.total)
        self.disk_bar.configure(progress_color=RED if u.free / u.total < 0.1 else ACCENT)

    def reset_filters(self):
        self.search_entry.delete(0, "end")
        self.focus_set()
        self.risk_filter.set(_("Tümü"))
        self.age_filter.set(_("Tüm zamanlar"))
        self.sort_by.set(SORTS[0])
        self.render_rows()

    def _debounced_render(self):
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(250, self.render_rows)

    def _visible(self, cat: str) -> tuple[list[Item], int]:
        """(filtered and sorted items, number before filtering)"""
        items = [i for i in self.items if i.category == cat and (i.size > 0 or i.note or i.kind == "app")]
        if not self.show_small.get():
            items = [i for i in items if i.size >= MIN_VISIBLE or i.kind in ("docker", "app")]
        total = len(items)
        q = self.search_entry.get().strip().lower()
        if q:
            items = [i for i in items if q in i.name.lower() or any(q in p.lower() for p in i.paths)
                     or q in i.description.lower()]
        risk = RISK_FILTER.get(self.risk_filter.get())
        if risk:
            items = [i for i in items if i.risk == risk]
        min_age = AGE_FILTER.get(self.age_filter.get(), 0)
        if min_age:
            items = [i for i in items if (days_since(i.last_modified) or 0) >= min_age]
        sort = self.sort_by.get()
        if sort == SORTS[1]:
            items.sort(key=lambda i: i.last_modified or float("inf"))
        elif sort == SORTS[2]:
            items.sort(key=lambda i: i.name.lower())
        else:
            items.sort(key=lambda i: -i.size)
        return items, total

    def refresh_sidebar(self):
        for key, _title in R.CATEGORIES:
            items = [i for i in self.items if i.category == key]
            size = sum(i.size for i in items)
            active = key == self.current_cat
            self.cat_buttons[key].configure(fg_color=SELECTED_BG if active else "transparent")
            self.cat_sizes[key].configure(text=fmt_size(size) if items else "—",
                                          bg_color=SELECTED_BG if active else self.sidebar_bg)
        cleanable = [i for i in self.items if i.kind != "app"]
        self.total_label.configure(
            text=_("Temizlenebilir: {size}\n{n} öğe").format(size=fmt_size(sum(i.size for i in cleanable)), n=len(self.items)))
        if self.session_freed:
            self.session_label.configure(text=_("✨ Bu oturumda boşaltılan: {size}").format(size=fmt_size(self.session_freed)))
        self.refresh_selection()

    def refresh_selection(self):
        sel = [i for i in self.items if i.selected]
        self.sel_label.configure(text=_("Seçili: {n} öğe · {size}").format(n=len(sel), size=fmt_size(selected_total(self.items))))

    def show_category(self, key: str):
        self.current_cat = key
        self.refresh_sidebar()
        self.render_rows()

    def render_rows(self):
        self._search_job = None
        for w in self.list_frame.winfo_children():
            w.destroy()
        self.row_vars.clear()
        title = dict(R.CATEGORIES)[self.current_cat]
        visible, total = self._visible(self.current_cat)
        self.cat_title.configure(text=f"{title}  ·  {fmt_size(sum(i.size for i in visible))}")
        what, after = R.CATEGORY_INFO.get(self.current_cat, ("", ""))
        self.info_what.configure(text=what)
        self.info_after.configure(text=after)
        self.count_label.configure(text=_("{shown} / {total} öğe gösteriliyor").format(shown=len(visible), total=total) if total else "")
        programs = self.current_cat == "programs"
        for b in self.bulk_buttons:
            b.pack_forget()
        self.apps_hint.pack_forget()
        self.apps_settings.pack_forget()
        if programs:
            self.apps_settings.pack(side="left", padx=(0, 10))
            self.apps_hint.pack(side="left")
        else:
            for b in self.bulk_buttons:
                b.pack(side="left", padx=(0, 8))
        self.list_frame._parent_canvas.yview_moveto(0)
        if not visible:
            if self.busy:
                msg = _("Taranıyor...")
            elif total:
                msg = _("Filtrelere uyan öğe yok. Filtreleri gevşet ya da 'Sıfırla'ya bas.")
            else:
                msg = (_("Burada temizlenecek bir şey yok. 🎉\n"
                       "Diğer kategorilere de bak: silecek bir şey bulamıyorsan muhtemelen halının altına "
                       "bakmamışsındır.\nEski projelerdeki node_modules'ler ve önbellekler genelde orada saklanır."))
            ctk.CTkLabel(self.list_frame, text=msg, text_color=MUTED).grid(row=0, column=0, columnspan=4, pady=40)
            return
        for r, item in enumerate(visible[:300]):
            self._row(r, item)
        if len(visible) > 300:
            ctk.CTkLabel(self.list_frame, text=_("+{n} öğe daha. Aramayı daralt.").format(n=len(visible) - 300),
                         text_color=MUTED).grid(row=301, column=0, columnspan=4, pady=10)

    def _row(self, r: int, item: Item):
        if item.kind == "app":
            ctk.CTkLabel(self.list_frame, text="📦", width=28, font=ctk.CTkFont(size=18)).grid(
                row=r, column=0, padx=(10, 4), pady=8, sticky="n")
        else:
            var = ctk.BooleanVar(value=item.selected)
            self.row_vars[item.id] = var

            def toggle(it=item, v=var):
                it.selected = v.get()
                self.refresh_selection()

            ctk.CTkCheckBox(self.list_frame, text="", width=28, variable=var, command=toggle).grid(
                row=r, column=0, padx=(10, 4), pady=8, sticky="n")
        body = ctk.CTkFrame(self.list_frame, fg_color="transparent")
        body.grid(row=r, column=1, sticky="ew", pady=6)
        ctk.CTkLabel(body, text=item.name, anchor="w", font=ctk.CTkFont(size=14, weight="bold")).pack(fill="x")

        days = days_since(item.last_modified)
        if item.kind == "app":
            if item.extra.get("last_used"):
                when = _("Son açılış") + ": " + ago(days)
            else:
                when = _("Kurulum") + ": " + ago(days)
        elif item.category == "projects":
            when = _("Projede son değişiklik") + ": " + ago(days) if days is not None else ""
        elif item.category == "files":
            when = _("Dosya tarihi") + ": " + ago(days) if days is not None else ""
        else:
            when = _("Son kullanım") + ": " + ago(days) if days is not None else ""
        desc = item.description + (f"  ·  {when}" if when else "")
        ctk.CTkLabel(body, text=desc, anchor="w", justify="left", wraplength=640,
                     text_color=MUTED, font=ctk.CTkFont(size=12)).pack(fill="x")
        if days is not None and days >= 90:
            idle = (_("{span} dokunulmamış") if item.category in ("files", "projects")
                    else _("{span} kullanılmıyor")).format(span=idle_for(days))
            ctk.CTkLabel(body, text="◔ " + idle, anchor="w",
                         text_color=AMBER, font=ctk.CTkFont(size=12, weight="bold")).pack(fill="x")
        if item.note:
            ctk.CTkLabel(body, text="⚠ " + item.note, anchor="w", text_color=RED,
                         font=ctk.CTkFont(size=12)).pack(fill="x")
        if item.paths:
            p = ctk.CTkLabel(body, text=item.display_path, anchor="w", text_color=ACCENT,
                             font=ctk.CTkFont(size=11), cursor="hand2")
            p.pack(fill="x")
            p.bind("<Button-1>", lambda _e, path=item.paths[0]: open_in_file_manager(path))
        hide = ctk.CTkLabel(body, text=_("Bunu bir daha gösterme"), anchor="w", text_color=("gray55", "gray45"),
                            font=ctk.CTkFont(size=11, underline=True), cursor="hand2")
        hide.pack(anchor="w")
        hide.bind("<Button-1>", lambda _e, it=item: self.ignore_item(it))
        if item.kind == "app":
            ctk.CTkButton(self.list_frame, text=_("Kaldır"), width=72, height=28, fg_color="transparent",
                          border_width=1, border_color=RED, text_color=RED, hover_color=("#fde2e2", "#3a1f1f"),
                          command=lambda it=item: self.ask_uninstall(it)).grid(
                row=r, column=2, padx=8, pady=10, sticky="n")
        else:
            label, color = RISK_STYLE[item.risk]
            ctk.CTkLabel(self.list_frame, text=label, fg_color=color, text_color="white", corner_radius=6,
                         width=64, font=ctk.CTkFont(size=11, weight="bold")).grid(
                row=r, column=2, padx=8, pady=10, sticky="n")
        size_text = fmt_size(item.size) if item.size else "?"
        ctk.CTkLabel(self.list_frame, text=size_text, width=90, anchor="e",
                     font=ctk.CTkFont(size=14, weight="bold")).grid(row=r, column=3, padx=(4, 14), pady=8, sticky="n")

    def _bulk(self, mode: str):
        for item in self._visible(self.current_cat)[0]:
            if item.kind == "app":
                continue
            if mode == "all":
                item.selected = True
            elif mode == "none":
                item.selected = False
            elif mode == "safe":
                item.selected = item.risk == R.SAFE
            if item.id in self.row_vars:
                self.row_vars[item.id].set(item.selected)
        self.refresh_selection()

    def set_busy(self, busy: bool):
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.scan_btn.configure(state=state)
        self.clean_btn.configure(state=state)

    # ------------------------------------------------------------- threads
    def _poll_events(self):
        try:
            while True:
                kind, payload = self.events.get_nowait()
                getattr(self, f"_on_{kind}")(payload)
        except queue.Empty:
            pass
        self.after(100, self._poll_events)

    def _on_status(self, payload):
        text, frac = payload
        self.status.configure(text=text)
        if frac is not None:
            self.progress.set(frac)

    def _on_scan_done(self, items):
        self.items = items
        apply_default_selection(self.items)
        if not self.settings.preselect_safe:
            for i in self.items:
                i.selected = False
        self.set_busy(False)
        self.progress.set(1)
        cleanable = sum(i.size for i in items if i.kind != "app")
        self.status.configure(text=_("Tarama bitti: {size} temizlenebilir alan bulundu. "
                                     "Güvenli olanlar önceden seçildi.").format(size=fmt_size(cleanable)))
        self.refresh_sidebar()
        self.render_rows()

    def _on_clean_done(self, payload):
        result, cleaned, before = payload
        self.set_busy(False)
        after = disk_usage()
        self._update_disk(after)
        self.session_freed += result.freed
        self.items = [i for i in self.items if i.id not in cleaned or i.size > 0]
        for i in self.items:
            i.selected = False
        self.refresh_sidebar()
        self.render_rows()
        where = _("Geri Dönüşüm Kutusu'na taşındı") if result.to_trash else _("boşaltıldı")
        self.status.configure(text=f"✅ {fmt_size(result.freed)} {where}.")
        CleanResultDialog(self, result, before, after)

    def start_scan(self):
        if self.busy:
            return
        self.set_busy(True)
        self.items = []
        self.refresh_sidebar()
        self.render_rows()
        self.progress.set(0)
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self):
        put = self.events.put
        put(("status", (_("Önbellekler ve araç klasörleri aranıyor..."), 0.02)))
        s = self.settings
        items = collect_items()
        for i in items:
            if i.contents_only:
                i.min_age_hours = s.temp_min_age_hours
        if s.scan_projects:
            put(("status", (_("Projeler aranıyor (node_modules, build, venv...)..."), 0.05)))
            roots = default_roots() + [r for r in s.extra_roots if os.path.isdir(r)]
            items += find_artifacts(roots, progress=lambda d: put(("status", (_("Projeler aranıyor: {d}").format(d=d), None))))

        def prog(done, total, item):
            put(("status", (_("Boyutlar hesaplanıyor ({done}/{total}): {name}").format(done=done, total=total, name=item.name), 0.05 + 0.85 * done / total)))

        measure_all(items, progress=prog)
        extras = []
        if s.scan_large_files:
            extras.append((_("Büyük dosyalar ve eski kurulum dosyaları aranıyor..."),
                           lambda: find_files(s.large_file_mb, s.old_download_days)))
        if s.scan_programs:
            extras.append((_("Kurulu programlar ve son kullanım tarihleri okunuyor..."), find_programs))
        extras.append((_("Geri Dönüşüm Kutusu kontrol ediliyor..."), lambda: [b for b in [recycle_bin_item()] if b]))
        for n, (text, fn) in enumerate(extras):
            put(("status", (text, 0.9 + 0.1 * n / len(extras))))
            try:
                items += fn()
            except Exception as e:  # noqa: BLE001 - optional steps must not break the scan
                put(("status", (_("{step} başarısız: {e}").format(step=text, e=e), None)))
        items = [i for i in items if not s.is_ignored(i)]
        put(("scan_done", items))

    def ask_clean(self):
        sel = [i for i in self.items if i.selected]
        if not sel or self.busy:
            InfoDialog(self, _("Seçim yok"), _("Önce temizlenecek öğeleri seç."))
            return
        ConfirmDialog(self, sel, self.use_trash.get(), self.run_clean)

    def run_clean(self):
        self.set_busy(True)
        self.progress.set(0)
        threading.Thread(target=self._clean_worker, args=(self.use_trash.get(), disk_usage()),
                         daemon=True).start()

    def _clean_worker(self, to_trash: bool, before):
        put = self.events.put

        def prog(done, total, item, freed):
            name = item.name if item else "bitti"
            put(("status", (_("🧹 Temizleniyor ({done}/{total}): {name}  ·  {size} boşaltıldı").format(
                done=done, total=total, name=name, size=fmt_size(freed)),
                            done / max(total, 1))))

        chosen = [i for i in self.items if i.selected]
        result = clean(self.items, to_trash=to_trash, progress=prog)
        put(("status", (_("Kalan boyutlar kontrol ediliyor..."), None)))
        for i in chosen:
            if i.kind == "path":
                i.path_sizes.clear()
                measure(i)
            else:
                i.size = 0
        put(("clean_done", (result, {i.id for i in chosen}, before)))

    def ignore_item(self, item: Item):
        key = item.paths[0] if item.paths and item.kind in ("path", "app") else item.id
        if key not in self.settings.ignored:
            self.settings.ignored.append(key)
            self.settings.save()
        self.items = [i for i in self.items if not self.settings.is_ignored(i)]
        self.status.configure(text=_("'{name}' gizlendi. Ayarlar > Gizlenenler'den geri alabilirsin.").format(name=item.name))
        self.refresh_sidebar()
        self.render_rows()

    # ---------------------------------------------------------------- updates
    def check_updates(self, manual: bool = False):
        if self.update_busy:
            return
        self.update_busy = True
        put = self.events.put

        def work():
            try:
                put(("update_checked", (updater.check(), None, manual)))
            except Exception as e:  # offline, rate limit...
                put(("update_checked", (None, str(e), manual)))
        threading.Thread(target=work, daemon=True).start()

    def _on_update_checked(self, payload):
        rel, err, manual = payload
        self.update_busy = False
        if err:
            if manual:
                InfoDialog(self, _("Güncelleme"), _("Güncellemeler denetlenemedi. İnternet bağlantını kontrol et.\n\n{e}").format(e=err))
            return
        if rel is None:
            if manual:
                InfoDialog(self, _("Güncelleme"), _("En güncel sürümü kullanıyorsun ({v}). 🎉").format(v=__version__))
            return
        self.update_rel = rel
        self.update_btn.configure(text=_("⬆ {v} var").format(v=rel.version))
        self.update_btn.pack(side="left", padx=4, before=self.first_menu_btn)
        if self.settings.auto_update and updater.can_self_update() and not manual:
            self.download_update(rel, restart=False)
        else:
            UpdateDialog(self, rel)

    def _update_clicked(self):
        if self.pending_update:
            UpdateDialog(self, self.update_rel, ready=True)
        elif self.update_rel:
            UpdateDialog(self, self.update_rel)

    def download_update(self, rel, restart: bool):
        if self.update_busy:
            return
        self.update_busy = True
        put = self.events.put

        def work():
            try:
                path = updater.download(rel, progress=lambda f: put(("update_progress", f)))
                put(("update_ready", (rel, path, restart, None)))
            except Exception as e:
                put(("update_ready", (rel, None, restart, str(e))))
        threading.Thread(target=work, daemon=True).start()

    def _on_update_progress(self, frac):
        self.update_btn.configure(text=_("⬆ indiriliyor %{p}").format(p=int(frac * 100)))

    def _on_update_ready(self, payload):
        rel, path, restart, err = payload
        self.update_busy = False
        if err or not path:
            self.update_btn.configure(text=_("⬆ {v} var").format(v=rel.version))
            self.status.configure(text=_("⚠ Güncelleme indirilemedi: {e}").format(e=err))
            return
        self.pending_update = path
        self.update_btn.configure(text=_("⬆ {v} hazır").format(v=rel.version))
        if restart:
            self.apply_update()
        else:
            self.status.configure(text=_("✅ DevSweep {v} indirildi. Kapattığında kendiliğinden kurulur.").format(v=rel.version))
            UpdateDialog(self, rel, ready=True)

    def apply_update(self):
        """Install the downloaded version now and restart into it."""
        if not self.pending_update:
            return
        if self.busy:
            InfoDialog(self, _("Güncelleme"), _("Şu an bir işlem sürüyor. Güncelleme, DevSweep'i kapattığında kurulacak."))
            return
        updater.install(self.pending_update, restart=True)
        self.pending_update = None
        self.destroy()

    def on_close(self):
        if self.pending_update:
            updater.install(self.pending_update, restart=False)
        self.destroy()

    def restart(self):
        """Start a fresh DevSweep process and close this one."""
        if getattr(sys, "frozen", False):
            cmd = [sys.executable]
        else:
            exe = sys.executable
            if IS_WIN and exe.lower().endswith("python.exe"):
                exe = exe[:-10] + "pythonw.exe"
            cmd = [exe, "-m", "devsweep"]
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")  # fresh onefile unpack
        subprocess.Popen(cmd, close_fds=True, env=env)
        self.destroy()

    def ask_uninstall(self, item: Item):
        when = ago(days_since(item.last_modified))
        size = fmt_size(item.size) if item.size else _("bilinmiyor")
        text = (f"{item.name}\n\n{_('Boyut')}: {size}\n"
                f"{_('Son açılış') if item.extra.get('last_used') else _('Kurulum')}: {when}\n\n"
                + _("Programın kendi kaldırıcısı açılacak. Windows yönetici izni isteyebilir. "
                    "Kaldırma bitince 'Yeniden tara'ya bas."))

        def go():
            ok, msg = run_uninstaller(item)
            self.status.configure(text=("✅ " if ok else "⚠ ") + msg)

        ConfirmTextDialog(self, _("Programı kaldır"), text, _("Kaldırıcıyı aç"), go)


# ----------------------------------------------------------------- dialogs
class WelcomeDialog(ctk.CTkToplevel):
    """First-run tour: what DevSweep is, how it works, why it is safe."""

    def __init__(self, master: App):
        super().__init__(master)
        self.app = master
        self.title(_("DevSweep'e hoş geldin"))
        self.geometry("640x600")
        self.resizable(False, False)
        self.transient(master)
        self.page = 0
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=34, pady=(24, 6))
        nav = ctk.CTkFrame(self, fg_color="transparent")
        nav.pack(fill="x", padx=34, pady=(0, 20))
        self.back_btn = ctk.CTkButton(nav, text=_("← Geri"), width=90, fg_color="transparent", border_width=1,
                                      text_color=("gray10", "gray90"), command=lambda: self.show(self.page - 1))
        self.back_btn.pack(side="left")
        self.dots = ctk.CTkLabel(nav, text="", font=ctk.CTkFont(size=18))
        self.dots.pack(side="left", expand=True)
        self.next_btn = ctk.CTkButton(nav, text=_("İleri →"), width=150, command=lambda: self.show(self.page + 1))
        self.next_btn.pack(side="right")
        self.shortcut = ctk.BooleanVar(value=IS_WIN and getattr(sys, "frozen", False))
        self.trash = ctk.BooleanVar(value=master.settings.to_trash)
        self.autoupd = ctk.BooleanVar(value=master.settings.auto_update)
        self.protocol("WM_DELETE_WINDOW", self.finish)
        self.pages = [self.p_hello, self.p_how, self.p_safe, self.p_ready]
        self.show(0)
        self.after(50, self.grab_set)

    def _h(self, text):
        ctk.CTkLabel(self.body, text=text, font=ctk.CTkFont(size=22, weight="bold")).pack(pady=(4, 10))

    def _p(self, text, **kw):
        ctk.CTkLabel(self.body, text=text, wraplength=560, justify=kw.pop("justify", "center"),
                     **kw).pack(pady=4, fill="x")

    def show(self, n: int):
        if n >= len(self.pages):
            self.finish()
            return
        self.page = max(0, n)
        for w in self.body.winfo_children():
            w.destroy()
        self.pages[self.page]()
        self.dots.configure(text="  ".join("●" if i == self.page else "○" for i in range(len(self.pages))))
        self.back_btn.configure(state="normal" if self.page else "disabled")
        last = self.page == len(self.pages) - 1
        self.next_btn.configure(text=_("Başlayalım! 🧹") if last else _("İleri →"),
                                fg_color=GREEN if last else ACCENT)

    def p_hello(self):
        self._img = load_logo(3)
        if self._img:
            tk.Label(self.body, image=self._img, bd=0,
                     bg=self._apply_appearance_mode(self.cget("fg_color"))).pack(pady=(0, 6))
        self._h(_("Merhaba! Ben DevSweep."))
        self._p(_("Yazılımcı bilgisayarlarında sessizce biriken çöpü bulurum: paket önbellekleri, eski "
                "emülatörler, unutulmuş node_modules klasörleri, aylardır açılmayan programlar."))
        self._p(_("Silecek bir şey bulamıyorsan muhtemelen halının altına bakmamışsındır. Ben bakarım. 😉"),
                text_color=AMBER, font=ctk.CTkFont(size=13, weight="bold"))
        self._p(_("Şu an arka planda bilgisayarını tarıyorum. Hiçbir şey silmiyorum, sadece bakıyorum."),
                text_color=MUTED)

    def p_how(self):
        self._h(_("3 adımda temizlik"))
        steps = [("1", _("Tara"), _("Açılır açılmaz kendiliğinden tarar. İstediğin zaman 'Yeniden tara'ya basabilirsin.")),
                 ("2", _("Seç"), _("Soldaki kategorilerde gez. Her kategorinin başında 'Bu nedir? / Silersen ne olur?' "
                              "açıklaması var. Filtrelerle '1 yıldır kullanılmayan' gibi aramalar yap.")),
                 ("3", _("Temizle"), _("Sağ alttaki 'Temizle'ye bas. Önce ne silineceğini gösteririm, onaylarsan "
                                  "silerim ve ne kadar yer açtığını gösteririm."))]
        for num, title, text in steps:
            row = ctk.CTkFrame(self.body, fg_color=("gray90", "gray18"), corner_radius=12)
            row.pack(fill="x", pady=6)
            ctk.CTkLabel(row, text=num, width=46, height=46, corner_radius=23, fg_color=ACCENT,
                         text_color="white", font=ctk.CTkFont(size=20, weight="bold")).pack(side="left", padx=14, pady=12)
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.pack(side="left", fill="x", expand=True, padx=(0, 14), pady=10)
            ctk.CTkLabel(col, text=title, anchor="w", font=ctk.CTkFont(size=15, weight="bold")).pack(fill="x")
            ctk.CTkLabel(col, text=text, anchor="w", justify="left", wraplength=440, text_color=MUTED).pack(fill="x")

    def p_safe(self):
        self._h(_("Önce güvenlik"))
        for risk, text in ((R.SAFE, _("Saf önbellek. Kendiliğinden yeniden oluşur. Sadece bunları önceden seçerim.")),
                           (R.CAUTION, _("Silinirse sonraki kullanımda yeniden indirilir. Zaman alabilir.")),
                           (R.RISKY, _("İçinde veri olabilir. Asla kendiliğinden seçmem, sen karar verirsin."))):
            row = ctk.CTkFrame(self.body, fg_color="transparent")
            row.pack(fill="x", pady=4)
            label, color = RISK_STYLE[risk]
            ctk.CTkLabel(row, text=label, width=76, fg_color=color, text_color="white", corner_radius=6,
                         font=ctk.CTkFont(size=12, weight="bold")).pack(side="left", padx=(0, 12))
            ctk.CTkLabel(row, text=text, anchor="w", justify="left", wraplength=460).pack(side="left", fill="x")
        ctk.CTkLabel(self.body, text="", height=6).pack()
        for line in (_("✔ Sen onaylamadan hiçbir şey silinmez."),
                     _("✔ Kişisel olabilecek her şey (büyük dosyalar, emülatör verileri) Riskli işaretlenir ve asla kendiliğinden seçilmez."),
                     _("✔ Programları dosyalarını silerek değil, kendi kaldırıcılarıyla kaldırırım."),
                     _("✔ Her temizlik kaydedilir. Ayarlar'dan neyin taranacağını seçebilirsin.")):
            self._p(line, justify="left", anchor="w")

    def p_ready(self):
        self._h(_("Hazırsın!"))
        self._p(_("Son birkaç küçük seçim. Hepsini sonra Ayarlar'dan değiştirebilirsin."), text_color=MUTED)
        box = ctk.CTkFrame(self.body, fg_color=("gray90", "gray18"), corner_radius=12)
        box.pack(fill="x", pady=14)
        if IS_WIN:
            ctk.CTkCheckBox(box, text=_("Masaüstüne DevSweep kısayolu ekle"), variable=self.shortcut).pack(
                anchor="w", padx=18, pady=(16, 8))
        ctk.CTkCheckBox(box, text=_("Silinenleri Geri Dönüşüm Kutusu'na gönder (daha temkinli, ama yer hemen açılmaz)"),
                        variable=self.trash).pack(anchor="w", padx=18, pady=8)
        ctk.CTkCheckBox(box, text=_("Güncellemeleri otomatik al (yeni sürüm çıkınca kendiliğinden indirilir)"),
                        variable=self.autoupd).pack(anchor="w", padx=18, pady=(8, 16))
        self._p(_("İpucu: En çok yer genelde 'Proje artıkları' ve 'Paket önbellekleri'nde çıkar. "
                "'30+ gün kullanılmayan' filtresiyle başla."), text_color=MUTED)
        self._p(_("Bu rehberi istediğin zaman üstteki '❔ Rehber' butonundan tekrar açabilirsin."), text_color=MUTED)

    def finish(self):
        s = self.app.settings
        first = not s.welcomed
        s.welcomed = True
        if self.page == len(self.pages) - 1:
            s.to_trash = self.trash.get()
            s.auto_update = self.autoupd.get()
            self.app.use_trash.set(s.to_trash)
            if IS_WIN and self.shortcut.get():
                ok, msg = create_desktop_shortcut()
                self.app.status.configure(text=_("✅ Masaüstüne kısayol eklendi.") if ok else _("⚠ Kısayol eklenemedi: {msg}").format(msg=msg))
        s.save()
        self.destroy()
        if first and not self.app.busy:
            self.app.status.configure(text=self.app.status.cget("text") + _("  ·  Soldaki kategorilerden başla."))


class UpdateDialog(ctk.CTkToplevel):
    """'A new version is out' (ready=False) or 'downloaded, restart?' (ready=True)."""

    def __init__(self, master: App, rel, ready: bool = False):
        super().__init__(master)
        self.app = master
        self.title(_("Güncelleme"))
        self.geometry("560x460")
        self.transient(master)
        ctk.CTkLabel(self, text=_("🎉 DevSweep {v} çıktı!").format(v=rel.version),
                     font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(20, 4))
        ctk.CTkLabel(self, text=_("Şu an kullandığın: {v}").format(v=__version__), text_color=MUTED).pack()
        notes = ctk.CTkTextbox(self, wrap="word", font=ctk.CTkFont(size=12))
        notes.pack(fill="both", expand=True, padx=20, pady=12)
        notes.insert("1.0", rel.notes.strip() or _("Yenilikler için GitHub sayfasına bak."))
        notes.configure(state="disabled")
        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(pady=(0, 16))
        if ready:
            ctk.CTkLabel(self, text=_("İndirildi. Şimdi yeniden başlatabilir ya da DevSweep'i kapattığında kurulmasını bekleyebilirsin."),
                         wraplength=500, text_color=MUTED).pack(before=btns, pady=(0, 8))
            ctk.CTkButton(btns, text=_("Kapatınca kur"), fg_color="gray40", hover_color="gray30",
                          command=self.destroy).pack(side="left", padx=8)
            ctk.CTkButton(btns, text=_("Yeniden başlat ve güncelle"), fg_color=GREEN, hover_color="#25804a",
                          command=lambda: (self.destroy(), master.apply_update())).pack(side="left", padx=8)
        elif updater.can_self_update():
            ctk.CTkButton(btns, text=_("Sonra"), fg_color="gray40", hover_color="gray30",
                          command=self.destroy).pack(side="left", padx=8)
            ctk.CTkButton(btns, text=_("Şimdi güncelle"), fg_color=GREEN, hover_color="#25804a",
                          command=lambda: (self.destroy(), master.download_update(rel, restart=True))).pack(side="left", padx=8)
        else:  # running from source: point to the release page
            ctk.CTkButton(btns, text=_("Sonra"), fg_color="gray40", hover_color="gray30",
                          command=self.destroy).pack(side="left", padx=8)
            ctk.CTkButton(btns, text=_("İndirme sayfasını aç"), fg_color=GREEN, hover_color="#25804a",
                          command=lambda: (self.destroy(), webbrowser.open(rel.page))).pack(side="left", padx=8)
        self.after(50, self.lift)


class InfoDialog(ctk.CTkToplevel):
    def __init__(self, master, title: str, text: str):
        super().__init__(master)
        self.title(title)
        self.geometry("560x320")
        self.transient(master)
        box = ctk.CTkTextbox(self, wrap="word", font=ctk.CTkFont(size=13))
        box.pack(fill="both", expand=True, padx=16, pady=(16, 8))
        box.insert("1.0", text)
        box.configure(state="disabled")
        ctk.CTkButton(self, text=_("Tamam"), command=self.destroy).pack(pady=(0, 14))
        self.after(50, self.grab_set)


class ConfirmTextDialog(ctk.CTkToplevel):
    def __init__(self, master, title: str, text: str, yes_text: str, on_yes):
        super().__init__(master)
        self.title(title)
        self.geometry("520x300")
        self.transient(master)
        ctk.CTkLabel(self, text=text, wraplength=470, justify="left").pack(fill="both", expand=True, padx=20, pady=16)
        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(pady=(0, 16))
        ctk.CTkButton(btns, text=_("Vazgeç"), fg_color="gray40", hover_color="gray30",
                      command=self.destroy).pack(side="left", padx=8)
        ctk.CTkButton(btns, text=yes_text, fg_color=RED, hover_color="#b53636",
                      command=lambda: (self.destroy(), on_yes())).pack(side="left", padx=8)
        self.after(50, self.grab_set)


class ConfirmDialog(ctk.CTkToplevel):
    def __init__(self, master: App, items: list[Item], to_trash: bool, on_yes):
        super().__init__(master)
        self.title(_("Temizliği onayla"))
        self.geometry("640x520")
        self.transient(master)
        self.on_yes = on_yes
        total = selected_total(master.items)
        ctk.CTkLabel(self, text=_("{n} öğe · {size}").format(n=len(items), size=fmt_size(total)),
                     font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(18, 2))
        how = (_("Geri Dönüşüm Kutusu'na taşınacak (yer, kutuyu boşaltınca açılır).") if to_trash
               else _("Kalıcı olarak silinecek. Geri Dönüşüm Kutusu'na gitmez."))
        ctk.CTkLabel(self, text=how, text_color=MUTED).pack()

        box = ctk.CTkTextbox(self, wrap="word", font=ctk.CTkFont(size=12))
        box.pack(fill="both", expand=True, padx=16, pady=12)
        lines = []
        risky = [i for i in items if i.risk == R.RISKY]
        if risky:
            lines.append(_("⚠ RİSKLİ ÖĞELER SEÇİLİ — içlerinde veri olabilir:"))
            lines += [f"   • {i.name} ({fmt_size(i.size)})" for i in risky]
            lines.append("")
        running = running_process_names()
        busy = sorted({i.process_hint for i in items if i.process_hint and any(
            n == i.process_hint.lower() or n.startswith(i.process_hint.lower()) for n in running)})
        if busy:
            lines.append(_("⚠ Şu programlar açık görünüyor; kapatırsan daha çok yer açılır: ") + ", ".join(busy))
            lines.append("")
        lines.append(_("Silinecekler:"))
        for i in sorted(items, key=lambda i: -i.size):
            lines.append(f"   • {fmt_size(i.size):>9}  {i.name}  [{RISK_STYLE[i.risk][0]}]")
        box.insert("1.0", "\n".join(lines))
        box.configure(state="disabled")

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(pady=(0, 16))
        ctk.CTkButton(btns, text=_("Vazgeç"), fg_color="gray40", hover_color="gray30",
                      command=self.destroy).pack(side="left", padx=8)
        ctk.CTkButton(btns, text=_("Evet, temizle"), fg_color=RED, hover_color="#b53636",
                      command=self._yes).pack(side="left", padx=8)
        self.after(50, self.grab_set)

    def _yes(self):
        self.destroy()
        self.on_yes()


class CleanResultDialog(ctk.CTkToplevel):
    """Animated summary: counter, confetti and disk bar moving before -> after."""

    DURATION = 1.8

    def __init__(self, master, result, before, after):
        super().__init__(master)
        self.title(_("Temizlik tamamlandı"))
        self.geometry("600x560")
        self.resizable(False, False)
        self.transient(master)
        self.result, self.before, self.after_usage = result, before, after
        dark = ctk.get_appearance_mode() == "Dark"
        self.bg = "#242424" if dark else "#ebebeb"
        self.fg = "#ffffff" if dark else "#111111"
        self.configure(fg_color=self.bg)

        self.canvas = tk.Canvas(self, width=600, height=230, bg=self.bg, highlightthickness=0)
        self.canvas.pack(fill="x")
        self.counter = self.canvas.create_text(300, 105, text="0 B", fill=self.fg,
                                               font=("Segoe UI", 44, "bold"))
        where = _("Geri Dönüşüm Kutusu'na taşındı") if result.to_trash else _("boşaltıldı 🎉")
        self.canvas.create_text(300, 160, text=where, fill=GREEN, font=("Segoe UI", 16, "bold"))
        self.canvas.create_text(300, 196, text=_("{n} dosya silindi").format(n=f"{result.deleted_files:,}".replace(",", ".")),
                                fill="#888888", font=("Segoe UI", 11))

        disk = ctk.CTkFrame(self, fg_color="transparent")
        disk.pack(fill="x", padx=40, pady=(6, 0))
        self.disk_text = ctk.CTkLabel(disk, text="", font=ctk.CTkFont(size=13))
        self.disk_text.pack(anchor="w")
        self.bar = ctk.CTkProgressBar(disk, height=16)
        self.bar.pack(fill="x", pady=6)
        self.free_text = ctk.CTkLabel(disk, text="", text_color=MUTED)
        self.free_text.pack(anchor="w")

        lines = []
        if result.skipped_files:
            lines.append(_("• {n} dosya kullanımda olduğu için atlandı "
                           "(ilgili program açık olabilir).").format(n=result.skipped_files))
        lines += [f"• {e}" for e in result.errors[:5]]
        if result.to_trash:
            lines.append(_("• Yer, Geri Dönüşüm Kutusu'nu boşalttığında açılır."))
        if result.log_path:
            lines.append("• " + _("Kayıt:") + f" {result.log_path}")
        if lines:
            ctk.CTkLabel(self, text="\n".join(lines), justify="left", anchor="w", wraplength=520, text_color=MUTED,
                         font=ctk.CTkFont(size=11)).pack(fill="x", padx=40, pady=(10, 0))
        ctk.CTkButton(self, text=_("Harika!"), width=140, height=36, command=self.destroy).pack(side="bottom", pady=16)

        self.start = time.time()
        self.confetti = []
        for _ in range(90):
            x = random.uniform(0, 600)
            y = random.uniform(-230, -10)
            w = random.uniform(5, 10)
            item = self.canvas.create_rectangle(x, y, x + w, y + w * 0.5, fill=random.choice(CONFETTI), width=0)
            self.confetti.append([item, random.uniform(-1.2, 1.2), random.uniform(2.5, 5.5),
                                  random.uniform(0, math.tau)])
        self.after(50, self.grab_set)
        self._tick()

    def _tick(self):
        t = min((time.time() - self.start) / self.DURATION, 1.0)
        e = ease_out(t)
        self.canvas.itemconfigure(self.counter, text=fmt_size(self.result.freed * e))
        b, a = self.before, self.after_usage
        if b and a:
            used = b.used + (a.used - b.used) * e
            free = b.free + (a.free - b.free) * e
            self.bar.set(used / b.total)
            self.bar.configure(progress_color=RED if free / b.total < 0.1 else GREEN if t >= 1 else ACCENT)
            self.disk_text.configure(text=_("Disk {root}  ·  boş alan {size}").format(root=disk_root(), size=fmt_size(free)))
            self.free_text.configure(text=_("Önce: {before} boş   →   Şimdi: {after} boş").format(before=fmt_size(b.free), after=fmt_size(a.free)))
        for c in self.confetti:
            item, dx, dy, phase = c
            c[3] += 0.25
            self.canvas.move(item, dx + math.sin(phase) * 1.5, dy)
        if t < 1.0 or time.time() - self.start < 3.2:
            self.after(16, self._tick)
        else:
            for c in self.confetti:
                self.canvas.delete(c[0])


def _section(parent, text: str):
    ctk.CTkLabel(parent, text=text, font=ctk.CTkFont(size=15, weight="bold"), anchor="w").pack(
        fill="x", pady=(16, 4))


class SettingsDialog(ctk.CTkToplevel):
    def __init__(self, master: App):
        super().__init__(master)
        self.app = master
        self.s = master.settings
        self.title(_("Ayarlar"))
        self.geometry("620x680")
        self.transient(master)
        body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=(10, 0))

        _section(body, _("Görünüm"))
        self.theme = ctk.StringVar(value={v: k for k, v in THEMES.items()}.get(self.s.theme, _("Sistem")))
        ctk.CTkSegmentedButton(body, values=list(THEMES), variable=self.theme).pack(anchor="w")
        lang_row = ctk.CTkFrame(body, fg_color="transparent")
        lang_row.pack(anchor="w", pady=(8, 0))
        ctk.CTkLabel(lang_row, text=_("Dil / Language:")).pack(side="left", padx=(0, 8))
        self.lang = ctk.StringVar(value=LANGUAGES.get(self.s.lang, LANGUAGES["auto"]))
        ctk.CTkOptionMenu(lang_row, values=list(LANGUAGES.values()), variable=self.lang,
                          width=170).pack(side="left")

        _section(body, _("Temizlik"))
        self.to_trash = ctk.BooleanVar(value=self.s.to_trash)
        self.preselect = ctk.BooleanVar(value=self.s.preselect_safe)
        ctk.CTkSwitch(body, text=_("Varsayılan olarak Geri Dönüşüm Kutusu'na gönder"), variable=self.to_trash).pack(anchor="w", pady=3)
        ctk.CTkSwitch(body, text=_("Taramadan sonra 'Güvenli' öğeleri otomatik seç"), variable=self.preselect).pack(anchor="w", pady=3)
        _section(body, _("Güncellemeler"))
        self.check_upd = ctk.BooleanVar(value=self.s.check_updates)
        self.auto_upd = ctk.BooleanVar(value=self.s.auto_update)
        ctk.CTkSwitch(body, text=_("Açılışta yeni sürüm var mı diye bak"), variable=self.check_upd).pack(anchor="w", pady=3)
        ctk.CTkSwitch(body, text=_("Güncellemeleri otomatik al (indir, kapatınca kur)"), variable=self.auto_upd).pack(anchor="w", pady=3)
        upd_row = ctk.CTkFrame(body, fg_color="transparent")
        upd_row.pack(anchor="w", pady=3)
        ctk.CTkButton(upd_row, text=_("Şimdi denetle"), width=120,
                      command=lambda: self.app.check_updates(manual=True)).pack(side="left")
        ctk.CTkLabel(upd_row, text=_("Kurulu sürüm: {v}").format(v=__version__), text_color=MUTED).pack(side="left", padx=10)
        self.temp_age = self._number(body, _("Temp klasöründe şu kadar saatten yeni dosyalara dokunma:"), self.s.temp_min_age_hours)

        _section(body, _("Neler taransın?"))
        self.scan_projects = ctk.BooleanVar(value=self.s.scan_projects)
        self.scan_programs = ctk.BooleanVar(value=self.s.scan_programs)
        self.scan_files = ctk.BooleanVar(value=self.s.scan_large_files)
        ctk.CTkSwitch(body, text=_("Projelerdeki artıklar (node_modules, build, venv...)"), variable=self.scan_projects).pack(anchor="w", pady=3)
        ctk.CTkSwitch(body, text=_("Kurulu programlar ve son kullanım tarihleri"), variable=self.scan_programs).pack(anchor="w", pady=3)
        ctk.CTkSwitch(body, text=_("Büyük dosyalar ve eski kurulum dosyaları"), variable=self.scan_files).pack(anchor="w", pady=3)
        self.large_mb = self._number(body, _("Büyük dosya sınırı (MB):"), self.s.large_file_mb)
        self.dl_days = self._number(body, _("İndirilenler'deki kurulum dosyaları şu kadar gün eskiyse göster:"), self.s.old_download_days)

        _section(body, _("Ek proje klasörleri"))
        ctk.CTkLabel(body, text=_("Ana klasör, Masaüstü, Belgeler ve sürücülerin kök klasörleri zaten taranıyor. "
                                "Projelerin başka bir yerdeyse buradan ekle."), text_color=MUTED,
                     wraplength=540, justify="left", anchor="w").pack(fill="x")
        self.roots = list(self.s.extra_roots)
        self.roots_box = ctk.CTkFrame(body, fg_color="transparent")
        self.roots_box.pack(fill="x")
        ctk.CTkButton(body, text=_("+ Klasör ekle"), width=120, command=self._add_root).pack(anchor="w", pady=4)

        _section(body, _("Gizlenenler"))
        ctk.CTkLabel(body, text=_("'Bunu bir daha gösterme' dediğin öğeler. Kaldırırsan sonraki taramada yeniden görünür."),
                     text_color=MUTED, wraplength=540, justify="left", anchor="w").pack(fill="x")
        self.ignored = list(self.s.ignored)
        self.ignored_box = ctk.CTkFrame(body, fg_color="transparent")
        self.ignored_box.pack(fill="x")

        _section(body, _("Kayıtlar"))
        ctk.CTkButton(body, text=_("Kayıt klasörünü aç"), width=160,
                      command=lambda: open_in_file_manager(os.path.join(app_data_dir(), "logs"))).pack(anchor="w")

        self._render_lists()
        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(pady=12)
        ctk.CTkButton(btns, text=_("Vazgeç"), fg_color="gray40", hover_color="gray30", command=self.destroy).pack(side="left", padx=8)
        ctk.CTkButton(btns, text=_("Kaydet"), command=self._save).pack(side="left", padx=8)
        self.after(50, self.grab_set)

    def _number(self, parent, text: str, value: int) -> ctk.StringVar:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=3)
        var = ctk.StringVar(value=str(value))
        ctk.CTkLabel(row, text=text, anchor="w").pack(side="left")
        ctk.CTkEntry(row, textvariable=var, width=70).pack(side="left", padx=8)
        return var

    def _list(self, box, values: list[str]):
        for w in box.winfo_children():
            w.destroy()
        if not values:
            ctk.CTkLabel(box, text=_("(boş)"), text_color=MUTED, anchor="w").pack(fill="x")
        for v in values:
            row = ctk.CTkFrame(box, fg_color=("gray88", "gray20"), corner_radius=6)
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=v, anchor="w", font=ctk.CTkFont(size=12)).pack(side="left", padx=8, fill="x", expand=True)
            ctk.CTkButton(row, text=_("Çıkar"), width=60, height=24, fg_color="transparent", text_color=RED,
                          hover_color=("gray80", "gray30"),
                          command=lambda val=v, lst=values: (lst.remove(val), self._render_lists())).pack(side="right", padx=4, pady=2)

    def _render_lists(self):
        self._list(self.roots_box, self.roots)
        self._list(self.ignored_box, self.ignored)

    def _add_root(self):
        d = filedialog.askdirectory(parent=self, title=_("Proje klasörü seç"))
        if d and os.path.normpath(d) not in self.roots:
            self.roots.append(os.path.normpath(d))
            self._render_lists()

    def _save(self):
        def num(var, default):
            try:
                return max(0, int(var.get()))
            except ValueError:
                return default
        s = self.s
        s.theme = THEMES[self.theme.get()]
        old_lang = s.lang
        s.lang = {v: k for k, v in LANGUAGES.items()}.get(self.lang.get(), "auto")
        s.to_trash = self.to_trash.get()
        s.preselect_safe = self.preselect.get()
        s.check_updates = self.check_upd.get()
        s.auto_update = self.auto_upd.get()
        s.temp_min_age_hours = num(self.temp_age, 24)
        s.scan_projects = self.scan_projects.get()
        s.scan_programs = self.scan_programs.get()
        s.scan_large_files = self.scan_files.get()
        s.large_file_mb = max(50, num(self.large_mb, 500))
        s.old_download_days = num(self.dl_days, 30)
        s.extra_roots = self.roots
        s.ignored = self.ignored
        s.save()
        ctk.set_appearance_mode(s.theme)
        self.app.use_trash.set(s.to_trash)
        self.app.status.configure(text=_("Ayarlar kaydedildi. Değişikliklerin etkisi için 'Yeniden tara'ya bas."))
        self.destroy()
        if s.lang != old_lang:
            ConfirmTextDialog(self.app, _("Dil değişti / Language changed"),
                              _("Yeni dil, DevSweep yeniden başlatılınca geçerli olur.\n"
                                "The new language applies after DevSweep restarts."),
                              _("Şimdi yeniden başlat / Restart now"), self.app.restart)


LICENSE_TEXT = """MIT Lisansı

Bu yazılım ücretsiz ve açık kaynaktır. Kullanabilir, kopyalayabilir, değiştirebilir,
birleştirebilir, yayınlayabilir, dağıtabilir, alt lisanslayabilir ve satabilirsin;
tek şart, bu telif ve izin bildiriminin tüm kopyalarda yer almasıdır.

YAZILIM "OLDUĞU GİBİ", HİÇBİR GARANTİ OLMAKSIZIN SUNULUR. Yazarlar, yazılımın
kullanımından doğan hiçbir talep, zarar veya yükümlülükten sorumlu tutulamaz.

—

MIT License · Copyright (c) 2026 DevSweep contributors

Permission is hereby granted, free of charge, to any person obtaining a copy of this
software and associated documentation files (the "Software"), to deal in the Software
without restriction, including without limitation the rights to use, copy, modify, merge,
publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons
to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or
substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE
FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
DEALINGS IN THE SOFTWARE.
"""


class AboutDialog(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title(_("DevSweep hakkında"))
        self.geometry("560x620")
        self.transient(master)
        png = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png")
        if os.path.exists(png):
            self._img = tk.PhotoImage(file=png).subsample(4)
            bg = self._apply_appearance_mode(self.cget("fg_color"))
            tk.Label(self, image=self._img, bd=0, bg=bg).pack(pady=(20, 6))
        ctk.CTkLabel(self, text="DevSweep", font=ctk.CTkFont(size=26, weight="bold")).pack()
        ctk.CTkLabel(self, text=_("Sürüm {v}").format(v=__version__), text_color=MUTED).pack()
        ctk.CTkLabel(self, text=_("Yazılımcı bilgisayarları için akıllı disk temizleyici.\n"
                                "Ücretsiz ve açık kaynak · MIT lisansı"), justify="center").pack(pady=8)
        links = ctk.CTkFrame(self, fg_color="transparent")
        links.pack()
        ctk.CTkButton(links, text=_("GitHub sayfası"), width=130, command=lambda: webbrowser.open(REPO_URL)).pack(side="left", padx=4)
        ctk.CTkButton(links, text=_("Hata bildir / öneri"), width=150,
                      command=lambda: webbrowser.open(REPO_URL + "/issues/new")).pack(side="left", padx=4)
        ctk.CTkButton(links, text=_("Güncellemeleri denetle"), width=150,
                      command=lambda: master.check_updates(manual=True)).pack(side="left", padx=4)
        box = ctk.CTkTextbox(self, wrap="word", font=ctk.CTkFont(size=11))
        box.pack(fill="both", expand=True, padx=20, pady=14)
        box.insert("1.0", LICENSE_TEXT)
        box.configure(state="disabled")
        ctk.CTkButton(self, text=_("Kapat"), command=self.destroy).pack(pady=(0, 14))
        self.after(50, self.grab_set)


class HistoryDialog(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title(_("Temizlik geçmişi"))
        self.geometry("600x520")
        self.transient(master)
        rows = history()
        total = sum(r["freed"] for r in rows if not r["to_trash"])
        ctk.CTkLabel(self, text=fmt_size(total), font=ctk.CTkFont(size=34, weight="bold"),
                     text_color=GREEN).pack(pady=(22, 0))
        ctk.CTkLabel(self, text=_("DevSweep ile şimdiye kadar boşaltılan toplam alan · {n} temizlik").format(n=len(rows)),
                     text_color=MUTED).pack()
        lst = ctk.CTkScrollableFrame(self)
        lst.pack(fill="both", expand=True, padx=16, pady=14)
        lst.grid_columnconfigure(1, weight=1)
        if not rows:
            ctk.CTkLabel(lst, text=_("Henüz temizlik yapılmadı."), text_color=MUTED).grid(row=0, column=0, pady=30)
        for n, r in enumerate(rows):
            ctk.CTkLabel(lst, text=r["time"], anchor="w").grid(row=n, column=0, sticky="w", padx=8, pady=4)
            how = _("Geri Dönüşüm Kutusu") if r["to_trash"] else _("kalıcı")
            ctk.CTkLabel(lst, text=_("{items} öğe · {files} dosya · {how}").format(items=r['items'], files=r['files'], how=how), text_color=MUTED,
                         anchor="w").grid(row=n, column=1, sticky="w", padx=8)
            ctk.CTkLabel(lst, text=fmt_size(r["freed"]), font=ctk.CTkFont(weight="bold")).grid(row=n, column=2, padx=8)
            lnk = ctk.CTkLabel(lst, text=_("kayıt"), text_color=ACCENT, cursor="hand2")
            lnk.grid(row=n, column=3, padx=8)
            lnk.bind("<Button-1>", lambda _e, f=r["file"]: os.startfile(f) if IS_WIN else None)
        ctk.CTkButton(self, text=_("Kapat"), command=self.destroy).pack(pady=(0, 14))
        self.after(50, self.grab_set)


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
