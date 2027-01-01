"""The website's languages for everything a customer reads outside the website: emails, download and unsubscribe pages.

English is the source text. `tr("ja", "Hello {name}", name=...)` looks the English up in `translations.py`; a missing
entry comes back in English, so an email is never blocked by a translation. The website sends the page's language
(`lang`) with sign-up, checkout and forms. It is kept as `lang` in the row's existing `attribution` JSON (no migration),
so later emails (follow-up, birthday) use it too. English is not stored: no `lang` means English.
"""

from __future__ import annotations

from datetime import date
from typing import Optional

from pydantic import BaseModel, field_validator

from app.core.config import settings
from app.core.translations import TEXTS

LANGS = ("en", "zh", "ja", "es")
HTML_LANG = {"en": "en", "zh": "zh-Hans", "ja": "ja", "es": "es"}


def known_lang(value: object) -> str:
    """One of LANGS; anything odd or missing is English, never an error (it must not stop a payment or a sign-up)."""
    return value if isinstance(value, str) and value in LANGS else "en"


class WithLang(BaseModel):
    """Mix-in for request bodies: the language of the page the person is on."""
    lang: str = "en"

    @field_validator("lang", mode="before")
    @classmethod
    def _known(cls, v):
        return known_lang(v)


def tr(lang: str, english: str, **values) -> str:
    text = TEXTS.get(english, {}).get(lang, english) if lang != "en" else english
    for key, value in values.items():  # not str.format: letters and names may hold braces
        text = text.replace("{" + key + "}", str(value))
    return text


def remember_lang(fields: dict, lang: str) -> dict:
    """`fields` (from attribution_fields) with the language added, ready to store with a row."""
    return fields if lang == "en" else {**fields, "attribution": {**fields.get("attribution", {}), "lang": lang}}


def stored_lang(row: Optional[dict]) -> str:
    """The language kept with an order, profile, enquiry or lead."""
    return known_lang(((row or {}).get("attribution") or {}).get("lang"))


def site_url(lang: str, path: str = "") -> str:
    """A website address in this language: site_url("zh", "/profile") -> https://www.../zh/profile."""
    return settings.frontend_url + ("" if lang == "en" else f"/{lang}") + path


_WEEKDAYS = {"zh": "一二三四五六日", "ja": "月火水木金土日", "es": ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")}
_MONTHS_ES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def nice_date(day: date, lang: str, weekday: bool = True) -> str:
    """"Tue 05 Jan 2027", "2027年1月5日（周二）", "2027年1月5日（火）", "mar 5 ene 2027"."""
    if lang == "es":
        return (f"{_WEEKDAYS['es'][day.weekday()]} " if weekday else "") + f"{day.day} {_MONTHS_ES[day.month - 1]} {day.year}"
    if lang in ("zh", "ja"):
        name = ("周" if lang == "zh" else "") + _WEEKDAYS[lang][day.weekday()]
        return f"{day.year}年{day.month}月{day.day}日" + (f"（{name}）" if weekday else "")
    return day.strftime("%a %d %b %Y" if weekday else "%d %b %Y")
