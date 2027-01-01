"""Mira on WhatsApp: help a person book a session, and tell them on WhatsApp when their payment arrives.

Called in the background from the Telnyx webhook (app/modules/whatsapp/router.py) for every new text from a
customer. She answers only people who came through an "Ask Mira" link, are still in a chat with her, or have a
coming session under their WhatsApp number. Nothing from anyone else is stored or sent to Claude. She also stays quiet when:
  - MIRA_WHATSAPP is off or a key is missing,
  - Sharan wrote to this person from the WhatsApp Business app in the last MIRA_QUIET_HOURS,
  - she handed this chat to Sharan in the last MIRA_QUIET_HOURS.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from fastapi.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.logging_setup import log_event
from app.core.scheduling import both_times
from app.modules.catalog.repo import get_catalog_repo
from app.modules.mira import brain
from app.modules.mira.access import asked_for_mira
from app.modules.mira.repo import MiraRepo, get_mira_repo
from app.modules.mira.telnyx import SendError, send_text
from app.modules.mira.tools import Context
from app.modules.orders.razorpay import get_razorpay
from app.modules.orders.repo import get_orders_repo
from app.modules.orders.service import money, receipt_number
from app.modules.whatsapp.service import contact_key

_log = logging.getLogger("mira")


def _same_number(a: str, b: str) -> bool:
    da, db = ("".join(c for c in str(x) if c.isdigit())[-8:] for x in (a, b))
    return bool(da) and da == db


async def handle_message(phone: str, text: str, repo: MiraRepo | None = None, ctx: Context | None = None) -> str | None:
    """Returns what Mira sent, or None when she stayed quiet."""
    if not settings.mira_enabled or not text.strip() or _same_number(phone, settings.whatsapp_business_number):
        return None
    contact = contact_key(phone)
    if not contact:
        return None
    repo = repo or get_mira_repo()
    since = datetime.now(timezone.utc) - timedelta(hours=settings.mira_quiet_hours)
    if await run_in_threadpool(repo.sharan_replied_since, contact, since):
        log_event(_log, "mira quiet: sharan is chatting", {})
        return None
    if await run_in_threadpool(repo.handed_over_since, contact, since):
        return None
    if not (asked_for_mira(text) or await run_in_threadpool(repo.chat_is_open, contact)
            or await run_in_threadpool(repo.coming_bookings, phone)):
        return None
    ctx = ctx or Context(phone=phone, catalog=get_catalog_repo(), orders=get_orders_repo(), razorpay=get_razorpay(), mira=repo)
    history = await run_in_threadpool(repo.history, contact)
    answer = await brain.reply(ctx, history, text[:2000])
    await run_in_threadpool(repo.add, contact, "user", {"text": text[:2000]})
    await run_in_threadpool(repo.add, contact, "assistant", {"text": answer, "handover": ctx.handed_over})
    try:
        await send_text(phone, answer)
    except SendError as exc:
        log_event(_log, "mira reply not sent", {"error": str(exc)}, level=logging.ERROR)
        return None
    log_event(_log, "mira replied", {"handover": ctx.handed_over})
    return answer


async def safe_handle(phone: str, text: str) -> None:
    """Background-task wrapper: a failure is logged, never raised into the webhook."""
    try:
        await handle_message(phone, text)
    except Exception as exc:
        log_event(_log, "mira failed", {"error": type(exc).__name__}, level=logging.ERROR)


def _paid_text(order: dict, confirmed: bool = True) -> str:
    lines, timezone_ = [], (order.get("attribution") or {}).get("timezone", "")
    for i in order.get("items") or []:
        when = ""
        if i.get("preferred_date"):
            when = " - " + both_times(date.fromisoformat(str(i["preferred_date"])), i["preferred_time"], timezone_)
        lines.append(f"• {i['title']}{when}")
    return ("Thank you, your payment is received 🙏\n" + "\n".join(lines) +
            f"\nTotal {money(order['total_minor'], order['currency'])} · order {receipt_number(order['id'])}\n"
            + (_CONFIRMED + (_REMIND if settings.mira_reminders_enabled else "") if confirmed else _CLASH) + f"\nYour receipt is on its way to {order.get('email')}. With warmth, Mira for SharanJi Baba")


_CONFIRMED = ("Your time is confirmed. So SharanJi can prepare your reading, please tell me the full name of the person it is for, "
              "and their date, time and place of birth.")
_REMIND = " Shall I also send you a WhatsApp reminder one hour before?"
_CLASH = "I'm sorry, someone else paid for this same time just before you. Please tell me what suits you and I will move you to another open time."


async def confirm_paid_on_whatsapp(order: dict) -> None:
    if not settings.mira_enabled or not order.get("phone"):
        return
    try:
        repo, mine = get_mira_repo(), {i["id"] for i in order.get("items") or []}
        rows = [b for b in await run_in_threadpool(repo.coming_bookings, order["phone"]) if b.get("order_item_id") in mine]
        text = _paid_text(order, all([await run_in_threadpool(repo.confirm, b) for b in rows]))
        await send_text(order["phone"], text)
        contact = contact_key(order["phone"])
        if contact:
            await run_in_threadpool(repo.add, contact, "assistant", {"text": text})
    except Exception as exc:
        log_event(_log, "mira payment confirmation not sent", {"order_id": order.get("id"), "error": type(exc).__name__},
                  level=logging.ERROR)
