"""Meta (Facebook / Instagram) Conversions API: tells Meta that an ad visitor left their details or paid.

Switched off until META_PIXEL_ID and META_CAPI_TOKEN are both set. Even then an event is sent only when the
visitor said yes to advertising cookies: the website adds the `meta` object to a request only after that yes.

What is sent: the event name, time, id, page, browser type, Meta's own two cookies and, for a paid order, the
amount. Never a name, email, phone, birth date, karmic number, IP address, item title or anything typed in a form.
The browser Pixel sends the same event with the same event_id, so Meta counts the pair once.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Optional

import httpx
from pydantic import BaseModel, ConfigDict, field_validator

from app.core.config import settings
from app.core.logging_setup import log_event

_log = logging.getLogger("meta")

GRAPH_URL = "https://graph.facebook.com"
_EVENT_ID = re.compile(r"[A-Za-z0-9-]{8,64}")
_COOKIE = re.compile(r"fb\.\d\.\d{10,16}\.[A-Za-z0-9_-]{1,500}(\.[A-Za-z0-9_-]{1,20})?")

# The page an event belongs to, by form. WizTec is a separate business, so its enquiries are not reported.
LEAD_PAGES = {"contact_us": "/", "numbersayso_app": "/free-reading", "tarot_app": "/free-tarot", "retreat": "/retreats"}
PURCHASE_PAGE = "/cart"


class MetaContext(BaseModel):
    """Sent by the website only after a yes to advertising cookies. A malformed value is dropped, never an error:
    ad tracking must not be able to block an enquiry or a payment."""
    model_config = ConfigDict(extra="ignore")
    event_id: str = ""
    fbp: str = ""
    fbc: str = ""

    @field_validator("event_id", mode="before")
    @classmethod
    def _id(cls, v):
        return v if isinstance(v, str) and _EVENT_ID.fullmatch(v) else ""

    @field_validator("fbp", "fbc", mode="before")
    @classmethod
    def _cookie(cls, v):
        return v if isinstance(v, str) and _COOKIE.fullmatch(v) else ""


def meta_enabled() -> bool:
    return bool(settings.meta_pixel_id and settings.meta_capi_token)


def build_event(name: str, event_id: str, ctx: MetaContext, page: str, user_agent: str,
                value_minor: Optional[int] = None, currency: str = "") -> dict:
    user = {"client_user_agent": user_agent[:500], "fbp": ctx.fbp, "fbc": ctx.fbc}
    event = {
        "event_name": name, "event_time": int(time.time()), "event_id": event_id, "action_source": "website",
        "event_source_url": settings.frontend_url + page, "user_data": {k: v for k, v in user.items() if v},
    }
    if value_minor is not None:
        event["custom_data"] = {"value": round(value_minor / 100, 2), "currency": currency}
    return event


async def _post(payload: dict) -> int:
    # A plain client on purpose: the shared request logging would write the token and cookies to the log.
    async with httpx.AsyncClient(timeout=5.0) as client:
        response = await client.post(f"{GRAPH_URL}/{settings.meta_api_version}/{settings.meta_pixel_id}/events", json=payload)
        return response.status_code


async def send_event(event: dict) -> None:
    """Background task. Failures are logged and forgotten; the enquiry or order is already saved."""
    payload: dict = {"data": [event], "access_token": settings.meta_capi_token}
    if settings.meta_test_event_code:
        payload["test_event_code"] = settings.meta_test_event_code
    try:
        code = await _post(payload)
        log_event(_log, "meta event sent" if code < 400 else "meta event refused", {"event": event["event_name"], "status": code},
                  level=logging.INFO if code < 400 else logging.WARNING)
    except Exception as exc:
        log_event(_log, "meta event failed", {"event": event["event_name"], "error": type(exc).__name__}, level=logging.WARNING)


def queue_lead(background, ctx: Optional[MetaContext], form: str, user_agent: str) -> None:
    if not (meta_enabled() and ctx and ctx.event_id and (ctx.fbp or ctx.fbc) and form in LEAD_PAGES):
        return
    background.add_task(send_event, build_event("Lead", ctx.event_id, ctx, LEAD_PAGES[form], user_agent))


def queue_purchase(background, ctx: Optional[MetaContext], order: dict, user_agent: str) -> None:
    """The order id is the event id, so a repeated confirmation and the browser's own event all count once."""
    if not (meta_enabled() and ctx and (ctx.fbp or ctx.fbc)):
        return
    background.add_task(send_event, build_event(
        "Purchase", str(order["id"]), ctx, PURCHASE_PAGE, user_agent, order["total_minor"], order["currency"]))
