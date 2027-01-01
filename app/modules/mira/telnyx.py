"""Send a WhatsApp text from the business number through the Telnyx API (replies inside the 24-hour window, templates outside it)."""

from __future__ import annotations

import httpx

from app.core.config import settings

SEND_URL = "https://api.telnyx.com/v2/messages/whatsapp"
MAX_BYTES = 4000  # WhatsApp text limit is 4096 bytes


class SendError(Exception):
    pass


def _fit(text: str) -> str:
    data = text.encode("utf-8")
    if len(data) <= MAX_BYTES:
        return text
    return data[:MAX_BYTES].decode("utf-8", errors="ignore").rstrip() + "…"


async def send_text(to: str, text: str) -> None:
    await _send(to, {"type": "text", "text": {"body": _fit(text), "preview_url": True}})


async def send_template(to: str, name: str, values: list[str], key: str, language: str = "en") -> None:
    """A message Mira starts herself: only an approved template is allowed outside the 24-hour window. `key` stops a double send."""
    await _send(to, {"type": "template", "template": {
        "name": name, "language": {"policy": "deterministic", "code": language},
        "components": [{"type": "body", "parameters": [{"type": "text", "text": v} for v in values]}]}}, {"Idempotency-Key": key})


async def _send(to: str, message: dict, headers: dict | None = None) -> None:
    payload = {"from": settings.whatsapp_business_number, "to": to, "whatsapp_message": message}
    if settings.telnyx_messaging_profile_id:
        payload["messaging_profile_id"] = settings.telnyx_messaging_profile_id
    try:
        # No body logging here: the message is private chat text.
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(SEND_URL, json=payload,
                                     headers={"Authorization": f"Bearer {settings.telnyx_api_key}", **(headers or {})})
    except httpx.HTTPError as exc:
        raise SendError(f"Telnyx unreachable: {type(exc).__name__}") from exc
    if resp.status_code >= 400:
        raise SendError(f"Telnyx returned {resp.status_code}")
