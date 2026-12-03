"""Email sending. EMAIL_MODE=mock logs the full email instead of sending it.

To go live: set EMAIL_MODE=resend, RESEND_API_KEY, RESEND_FROM_EMAIL (a Resend-verified
domain; DNS records live with the Zoho-hosted domain) and optionally EMAIL_REPLY_TO.
Nothing else in the codebase changes.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from typing import Callable, Optional
from html import unescape

import httpx

from app.core.config import settings
from app.core.http_logging import async_hooks_for
from app.core.logging_setup import log_event

_log = logging.getLogger("email")
RESEND_URL = "https://api.resend.com/emails"


class EmailError(RuntimeError):
    pass


# Every email the site sends is written to `email_log` (kind, recipient, sent/failed) for the Insights tab.
# main.py installs the recorder when Supabase is configured; tests and scripts run without it.
# Signature: recorder(kind, recipient, status, provider_id, error). Must never raise into a send.
_recorder: Optional[Callable[[str, str, str, str, str], None]] = None


def set_recorder(fn: Optional[Callable[[str, str, str, str, str], None]]) -> None:
    global _recorder
    _recorder = fn


async def _record(kind: str, to: str, status: str, provider_id: str = "", error: str = "") -> None:
    if _recorder is None:
        return
    try:
        await asyncio.to_thread(_recorder, kind, to, status, provider_id, error)
    except Exception as exc:  # a logging hiccup never affects the email itself
        log_event(_log, "email log write failed", {"kind": kind, "error": type(exc).__name__}, level=logging.WARNING)


def html_to_text(html: str) -> str:
    """Plain-text twin of our (simple, table-based) templates: links become `label (url)`, blocks become lines."""
    text = re.sub(r"(?is)<(style|script).*?</\1>", "", html)
    text = re.sub(r'(?is)<a\s[^>]*href="([^"]*)"[^>]*>(.*?)</a>', lambda m: f"{re.sub(r'<[^>]+>', '', m.group(2)).strip()} ({unescape(m.group(1))})", text)
    text = re.sub(r"(?i)<br\s*/?>|</(p|tr|li|table|h\d)>", "\n", text)
    text = unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


@dataclass
class EmailResult:
    provider_id: str
    mode: str


async def send_email(
    *, to: str, subject: str, html: str, kind: str, headers: dict[str, str] | None = None, reply_to: str | None = None,
    record: bool = True,
) -> EmailResult:
    """Send one email. `kind` (otp, purchase, newsletter...) is for logging/analytics.
    `reply_to` overrides EMAIL_REPLY_TO (the team notification replies straight to the guest).
    `record=False` for callers that already keep their own email_log row (the daily jobs and newsletters)."""
    try:
        result = await _send(to=to, subject=subject, html=html, kind=kind, headers=headers, reply_to=reply_to)
    except Exception as exc:
        if record:
            await _record(kind, to, "failed", error=str(exc)[:300])
        raise
    if record:
        await _record(kind, to, "sent", provider_id=result.provider_id)
    return result


async def _send(
    *, to: str, subject: str, html: str, kind: str, headers: dict[str, str] | None, reply_to: str | None
) -> EmailResult:
    if settings.email_mode == "mock":
        # Full content is logged on purpose so OTPs can be read from the log while mocked.
        # Use raw logging (not log_event/redact) so the OTP stays visible in mock mode only.
        _log.info(
            "[MOCK EMAIL] kind=%s to=%s subject=%s",
            kind,
            to,
            subject,
            extra={"data": {"kind": kind, "to": to, "subject": subject, "html": html, "headers": headers, "reply_to": reply_to}},
        )
        return EmailResult(provider_id=f"mock-{kind}", mode="mock")

    if not settings.resend_api_key:
        raise EmailError("EMAIL_MODE=resend but RESEND_API_KEY is not set")

    # A text/plain alternative next to the HTML is one of the cheapest signals that mail is human, not bulk.
    payload: dict = {"from": settings.resend_from, "to": [to], "subject": subject, "html": html, "text": html_to_text(html)}
    if reply_to or settings.email_reply_to:
        payload["reply_to"] = reply_to or settings.email_reply_to
    if headers:
        payload["headers"] = headers

    async with httpx.AsyncClient(timeout=20.0, event_hooks=async_hooks_for("resend")) as client:
        resp = await client.post(
            RESEND_URL, json=payload, headers={"Authorization": f"Bearer {settings.resend_api_key}"}
        )
    if resp.status_code >= 400:
        log_event(_log, "resend rejected email", {"kind": kind, "to": to, "status": resp.status_code, "body": resp.text[:300]}, level=logging.ERROR)
        raise EmailError(f"Resend returned {resp.status_code}: {resp.text[:200]}")
    return EmailResult(provider_id=resp.json().get("id", ""), mode="resend")
