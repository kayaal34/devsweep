"""Tiny translation layer.

Source strings are Turkish; `_()` returns the English text when the UI language
is English. The language is fixed once per process (decided at import time) so
module-level constants can be translated too. Changing it needs a restart.

Order of precedence: DEVSWEEP_LANG env var, "lang" in settings.json, system UI language.
"""
from __future__ import annotations

import json
import locale
import os
import sys

LANGUAGES = {"auto": "Otomatik / Auto", "tr": "Türkçe", "en": "English"}


def _settings_lang() -> str:
    base = os.environ.get("DEVSWEEP_DATA")
    if not base:
        if sys.platform == "win32":
            base = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "DevSweep")
        else:
            base = os.path.join(os.path.expanduser("~"), ".devsweep")
    try:
        with open(os.path.join(base, "settings.json"), encoding="utf-8") as f:
            return str(json.load(f).get("lang", "auto"))
    except (OSError, ValueError, AttributeError):
        return "auto"


def system_lang() -> str:
    if sys.platform == "win32":
        try:
            import ctypes
            if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x1F:  # LANG_TURKISH
                return "tr"
            return "en"
        except (AttributeError, OSError):
            pass
    code = (os.environ.get("LC_ALL") or os.environ.get("LANG") or (locale.getlocale()[0] or "")).lower()
    return "tr" if code.startswith(("tr", "turkish")) else "en"


def detect() -> str:
    choice = os.environ.get("DEVSWEEP_LANG") or _settings_lang()
    return choice if choice in ("tr", "en") else system_lang()


LANG = detect()


def _(text: str) -> str:
    if LANG == "tr":
        return text
    from .locale_en import EN
    return EN.get(text, text)
