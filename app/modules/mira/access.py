"""Who Mira may answer on WhatsApp. She shares Sharan's own number, so everyone else must meet silence."""

from __future__ import annotations

from urllib.parse import quote

from app.core.config import settings

START_TAG = "#reading"  # ends the ready-made message behind every "Ask Mira" link, in any language
START_TEXT = f"Hi Mira, please help me with a personal session with Sharan. {START_TAG}"


def start_link() -> str:
    """The wa.me address behind "Ask Mira"; empty while she is switched off, so no page or email shows it."""
    if not settings.mira_enabled:
        return ""
    return f"https://wa.me/{_digits(settings.whatsapp_business_number)}?text={quote(START_TEXT)}"


def asked_for_mira(text: str) -> bool:
    return START_TAG in text.lower()


def _digits(v) -> str:
    return "".join(c for c in str(v or "") if c.isdigit())


def e164(saved: str) -> str:
    """A saved phone number as +<country code><number>, or "" if the country can't be known. 8 digits alone are Singapore."""
    own, typed = _digits(saved), str(saved or "").strip()
    if len(own) == 8 and not typed.startswith("+"):
        return "+65" + own
    if own.startswith("00"):
        own = own[2:]
    elif not typed.startswith("+"):
        return ""
    return "+" + own if 8 <= len(own) <= 15 else ""


def same_person(whatsapp: str, saved: str) -> bool:
    """Is the number typed at checkout this WhatsApp number? Booking details depend on it, so the country code must
    agree. A number typed without one counts only as a Singapore number (8 digits)."""
    wa, own = _digits(whatsapp), _digits(saved)
    if len(own) == 8 and not str(saved).strip().startswith("+"):
        own = "65" + own
    elif own.startswith("00"):
        own = own[2:]
    return len(wa) >= 8 and wa == own
