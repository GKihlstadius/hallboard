"""User interface languages: English (source text) and Swedish."""
from __future__ import annotations

import locale
import os

from .i18n_sv import SV

LANGUAGES = {"en": "English", "sv": "Svenska"}
_lang = "en"


def detect() -> str:
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(var, "")
        if v:
            return "sv" if v.lower().startswith("sv") else "en"
    try:
        loc = locale.getlocale()[0] or ""
    except ValueError:
        loc = ""
    return "sv" if loc.lower().startswith(("sv", "swedish")) else "en"


def set_language(code: str | None) -> str:
    """code: 'en', 'sv' or None/'' for the system language. Returns the language in use."""
    global _lang
    _lang = code if code in LANGUAGES else detect()
    return _lang


def language() -> str:
    return _lang


def tr(text: str) -> str:
    if _lang == "sv":
        return SV.get(text, text)
    return text
