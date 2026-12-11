"""WhatsApp chats from Telnyx (WhatsApp Business app coexistence), reduced to what the Insights tab counts.

Privacy: message text, names and phone numbers never leave this module. Each chat partner becomes a keyed
hash, so the dashboard can count chats, new contacts and reply times without knowing who anyone is.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time
from datetime import datetime, timezone
from typing import Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from app.core.config import settings

TOLERANCE_SECONDS = 300  # Telnyx: reject webhooks older than 5 minutes
_SKIP_BODY_TYPES = {"edit", "revoke", "reaction"}  # changes to earlier messages, not new ones


def configured() -> bool:
    return bool(settings.telnyx_public_key)


def verify_signature(raw: bytes, signature_b64: str, timestamp: str, now: Optional[float] = None) -> bool:
    """Telnyx signs `{timestamp}|{raw body}` with Ed25519; the public key is base64 in the portal."""
    if not (settings.telnyx_public_key and signature_b64 and timestamp):
        return False
    try:
        ts = int(timestamp)
        if abs((now if now is not None else time.time()) - ts) > TOLERANCE_SECONDS:
            return False
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(settings.telnyx_public_key.strip()))
        key.verify(base64.b64decode(signature_b64), f"{timestamp}|".encode() + raw)
        return True
    except (ValueError, InvalidSignature, TypeError):
        return False


def contact_key(number: str) -> str:
    """Keyed hash of a phone number: stable for counting, useless for finding the person."""
    # Last 8 digits only, so "+65 9123 4567" on WhatsApp matches "91234567" typed into a form.
    digits = "".join(c for c in str(number or "") if c.isdigit())[-8:]
    if len(digits) < 6:
        return ""
    secret = (settings.whatsapp_hash_key or settings.otp_secret).encode()
    return hmac.new(secret, f"wa:{digits}".encode(), hashlib.sha256).hexdigest()[:32]


def _number(v) -> str:
    if isinstance(v, dict):
        return v.get("phone_number") or ""
    if isinstance(v, list):
        return _number(v[0]) if v else ""
    return str(v or "")


def to_event(envelope: dict) -> Optional[dict]:
    """One Telnyx webhook -> one row for whatsapp_events, or None when it is not a new WhatsApp message."""
    data = (envelope or {}).get("data") or {}
    p = data.get("payload") or {}
    if str(p.get("type") or "").upper() != "WHATSAPP":
        return None
    body = p.get("body") if isinstance(p.get("body"), dict) else {}
    if str(body.get("type") or "").lower() in _SKIP_BODY_TYPES:
        return None
    kind = data.get("event_type")
    if kind == "message.received":
        direction, origin, other = "in", "customer", _number(p.get("from"))
    elif kind == "message.echo":
        direction, origin, other = "out", "phone_app", _number(p.get("to"))
    elif kind == "message.sent":
        direction, origin, other = "out", "api", _number(p.get("to"))
    else:
        return None
    if not other or not data.get("id"):
        return None
    when = data.get("occurred_at") or datetime.now(timezone.utc).isoformat()
    return {"event_id": str(data["id"])[:100], "occurred_at": when, "direction": direction, "origin": origin,
            "contact": contact_key(other)}


def customer_text(envelope: dict) -> tuple[str, str] | None:
    """(customer's number, text) for a new text message from a customer, for Mira. None for anything else.
    The text is handed straight to Mira and never stored by this module."""
    data = (envelope or {}).get("data") or {}
    p = data.get("payload") or {}
    if data.get("event_type") != "message.received" or str(p.get("type") or "").upper() != "WHATSAPP":
        return None
    body = p.get("body") if isinstance(p.get("body"), dict) else {}
    kind = str(body.get("type") or "").lower()
    if kind == "text":
        text = ((body.get("text") or {}).get("body") or "") if isinstance(body.get("text"), dict) else str(body.get("text") or "")
    elif kind == "interactive":
        reply = (body.get("interactive") or {})
        text = str((reply.get("button_reply") or reply.get("list_reply") or {}).get("title") or "")
    elif kind == "button":
        text = str((body.get("button") or {}).get("text") or "")
    else:
        return None
    number = _number(p.get("from"))
    return (number, text.strip()) if number and text.strip() else None
