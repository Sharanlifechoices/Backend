"""Payment fulfilment: turns a verified payment into a paid order, bookings and a confirmation email.

Called from both /checkout/verify and the Razorpay webhook, possibly more than once for the same
payment. Every step is idempotent, and the side effects re-run on a replay so a crash half-way
through is healed by the next call.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi.concurrency import run_in_threadpool

from app.core.email import send_email
from app.core.email_templates import purchase_email
from app.core.languages import nice_date, stored_lang, tr
from app.core.logging_setup import log_event
from app.core.scheduling import customer_time
from app.modules.catalog.repo import CatalogRepo
from app.modules.catalog.types import is_deliverable
from app.modules.downloads.links import EMAIL_LINK_DAYS, download_link
from app.modules.mira.access import start_link
from app.modules.orders.repo import OrdersRepo

_log = logging.getLogger(__name__)


def money(minor: int, currency: str) -> str:
    return f"{currency} {minor / 100:,.2f}"


def receipt_number(order_id: str) -> str:
    """Short, stable number for receipts and support ("ML-1A2B3C4D"), taken from the order id."""
    return "ML-" + str(order_id).replace("-", "")[:8].upper()


def _paid_date(order: dict, lang: str) -> str:
    raw = order.get("paid_at")
    try:
        when = datetime.fromisoformat(str(raw).replace("Z", "+00:00")) if raw else datetime.now(ZoneInfo("Asia/Singapore"))
        return nice_date(when.astimezone(ZoneInfo("Asia/Singapore")).date(), lang, weekday=False)
    except ValueError:
        return ""


def build_receipt(order: dict, items: list[dict], lang: str = "en") -> dict:
    return {
        "number": receipt_number(order["id"]),
        "date": _paid_date(order, lang),
        "payment_ref": order.get("razorpay_payment_id") or "",
        "lines": [(i["title"], money(i.get("price_minor", 0), i.get("currency") or order["currency"])) for i in items],
        "total": money(order["total_minor"], order["currency"]),
    }


def _detail(item: dict, timezone: str = "", lang: str = "en") -> str:
    if not item.get("preferred_date"):
        return ""
    day = date.fromisoformat(str(item["preferred_date"]))
    theirs = customer_time(day, item["preferred_time"], timezone, lang)
    own = tr(lang, " - your time: {when}", when=theirs) if theirs else ""
    return tr(lang, "{day}, {time} Singapore time{own} (to be confirmed)", day=nice_date(day, lang), time=item["preferred_time"], own=own)


def _emailed_link(line: dict, current: dict, lang: str) -> str:
    """A private, expiring link for this purchased line (never the file's own address); empty if there is no file."""
    if not is_deliverable(line["type"]) or not current.get("pdf_url") or not line.get("id"):
        return ""
    return download_link(line["id"], EMAIL_LINK_DAYS * 86400, ui=lang)


async def send_purchase_confirmation(repo: OrdersRepo, catalog: CatalogRepo, order: dict, items: list[dict]) -> bool:
    """Send the confirmation at most once per order. The claim is released on failure so a retry can resend."""
    claimed = False
    try:
        claimed = await run_in_threadpool(repo.claim_confirmation_email, order["id"])
        if not claimed:
            return False
        await run_in_threadpool(catalog.all_active)
        lang = stored_lang(order)
        lines, timezone = [], (order.get("attribution") or {}).get("timezone", "")
        for i in items:
            current = catalog.get(i["item_id"]) or {}
            lines.append({"item_id": i["item_id"], "type": i["type"], "title": i["title"], "subtitle": i.get("subtitle") or "",
                          "pdf_url": _emailed_link(i, current, lang), "detail": _detail(i, timezone, lang)})
        subject, html = purchase_email(order.get("customer_name") or "there", lines, money(order["total_minor"], order["currency"]),
                                       build_receipt(order, items, lang), lang, start_link())
        await send_email(to=order["email"], subject=subject, html=html, kind="purchase")
        return True
    except Exception as exc:  # EmailError, catalog/db hiccups: never fail a paid order over an email
        log_event(_log, "purchase email failed", {"order_id": order["id"], "error": type(exc).__name__}, level=logging.ERROR)
        if claimed:
            try:
                await run_in_threadpool(repo.release_confirmation_email, order["id"])
            except Exception:
                log_event(_log, "could not release email claim", {"order_id": order["id"]}, level=logging.ERROR)
        return False


async def fulfil_paid_order(
    repo: OrdersRepo, catalog: CatalogRepo, razorpay_order_id: str, payment_id: str
) -> dict | None:
    """Returns the paid order, or None if we have no such order."""
    order = await run_in_threadpool(repo.by_razorpay_id, razorpay_order_id)
    if order is None:
        return None
    won = await run_in_threadpool(repo.mark_paid, razorpay_order_id, payment_id)
    first = won is not None
    order = {**order, "status": "paid", "razorpay_payment_id": order.get("razorpay_payment_id") or payment_id,
             **({"paid_at": won.get("paid_at")} if won else {})}
    items = await run_in_threadpool(repo.items, order["id"])
    bookings = await run_in_threadpool(repo.ensure_bookings, order, items)
    if first and order["source"] == "cart" and order.get("user_id"):
        await run_in_threadpool(repo.remove_cart_lines, order["user_id"], items)
    emailed = await send_purchase_confirmation(repo, catalog, order, items)
    log_event(
        _log, "order fulfilled",
        {"order_id": order["id"], "first_time": first, "bookings": bookings, "emailed": emailed, "items": len(items)},
    )
    return {**order, "items": items}
