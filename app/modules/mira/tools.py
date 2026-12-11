"""What Mira can do on WhatsApp: read the catalog and the schedule, create a payment link, save a retreat
enquiry or a lead, and hand the chat to Sharan. Every tool returns a small dict that goes back to the model."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from html import escape
from typing import Any

from fastapi.concurrency import run_in_threadpool
from pydantic import EmailStr, TypeAdapter, ValidationError

from app.core.attribution import Attribution, attribution_fields
from app.core.config import settings
from app.core.email import send_email
from app.core.logging_setup import log_event
from app.core.scheduling import BOOKING_WINDOW_DAYS, SLOTS, today_sgt
from app.modules.cart.rules import check_line
from app.modules.catalog.repo import CatalogRepo
from app.modules.orders.razorpay import RazorpayClient, RazorpayError
from app.modules.orders.repo import OrdersRepo
from app.modules.orders.service import money, receipt_number

_log = logging.getLogger("mira")
LINK_HOURS = 2  # payment links expire so an unpaid hold does not block a slot for long
WHATSAPP = Attribution(source="whatsapp", medium="mira")
CONSENT = "Agreed in a WhatsApp chat with Mira that My LifeChoices may contact them about this."
_email = TypeAdapter(EmailStr)

TOOLS: list[dict] = [
    {"name": "list_offers",
     "description": "Sessions (one-to-one readings), books, guides and courses with live prices. Use before quoting any price.",
     "input_schema": {"type": "object", "properties": {
         "kind": {"type": "string", "enum": ["sessions", "books", "all"], "description": "sessions = needs a date and time"}},
         "required": ["kind"]}},
    {"name": "check_availability",
     "description": f"Free session times (Singapore time) on one date, today up to {BOOKING_WINDOW_DAYS} days ahead.",
     "input_schema": {"type": "object", "properties": {"date": {"type": "string", "description": "YYYY-MM-DD"}},
                      "required": ["date"]}},
    {"name": "create_payment",
     "description": ("Create the order and a payment link once the person has confirmed what they want. Sessions need "
                     "date and time from check_availability. Needs their name and email."),
     "input_schema": {"type": "object", "properties": {
         "items": {"type": "array", "minItems": 1, "maxItems": 5, "items": {"type": "object", "properties": {
             "item_id": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD, sessions only"},
             "time": {"type": "string", "description": f"one of {', '.join(SLOTS)}, sessions only"}},
             "required": ["item_id"]}},
         "name": {"type": "string"}, "email": {"type": "string"}},
         "required": ["items", "name", "email"]}},
    {"name": "save_retreat_enquiry",
     "description": "Save a retreat or teacher-training enquiry for Siddharth ji and the team, after the person agreed.",
     "input_schema": {"type": "object", "properties": {
         "name": {"type": "string"}, "email": {"type": "string"},
         "preferred_dates": {"type": "string"}, "guests": {"type": "integer"},
         "room": {"type": "string", "enum": ["", "twin", "private", "unsure"]},
         "message": {"type": "string", "description": "which retreat or course, questions, in their words"},
         "language": {"type": "string"}},
         "required": ["name", "message"]}},
    {"name": "save_lead",
     "description": "Save someone who wants SharanJi's team to follow up about anything else, after they agreed.",
     "input_schema": {"type": "object", "properties": {
         "name": {"type": "string"}, "email": {"type": "string"},
         "note": {"type": "string", "description": "one line: what they want"}},
         "required": ["name", "note"]}},
    {"name": "handover_to_sharan",
     "description": "Pass the chat to SharanJi personally. Mira stops replying to this person afterwards.",
     "input_schema": {"type": "object", "properties": {"reason": {"type": "string"}}, "required": ["reason"]}},
]


@dataclass
class Context:
    phone: str
    contact: str
    catalog: CatalogRepo
    orders: OrdersRepo
    razorpay: RazorpayClient
    leads: Any = None
    enquiries: Any = None
    handed_over: bool = field(default=False)


def _clean_email(v) -> str:
    try:
        return str(_email.validate_python(str(v or "").strip())).lower()
    except ValidationError:
        return ""


def _offer(i: dict) -> dict:
    return {"item_id": i["id"], "title": i["title"], "subtitle": i.get("subtitle") or "", "type": i["type"],
            "price": money(i["price_minor"], i["currency"]), "needs_date_and_time": bool(i["requires_schedule"])}


async def list_offers(ctx: Context, kind: str = "all") -> dict:
    items = [i for i in await run_in_threadpool(ctx.catalog.all_active) if i.get("price_minor") is not None]
    if kind == "sessions":
        items = [i for i in items if i["requires_schedule"]]
    elif kind == "books":
        items = [i for i in items if not i["requires_schedule"]]
    return {"offers": [_offer(i) for i in items]}


async def check_availability(ctx: Context, date: str) -> dict:  # noqa: A002 - tool argument name
    try:
        day = _parse_day(date)
    except ValueError as exc:
        return {"error": str(exc)}
    taken = set(await run_in_threadpool(ctx.orders.unavailable_slots, day.isoformat()))
    free = [s for s in SLOTS if s not in taken]
    return {"date": day.isoformat(), "weekday": day.strftime("%A"), "free_times_sgt": free}


def _parse_day(value: str) -> date:
    try:
        day = date.fromisoformat(str(value).strip())
    except ValueError:
        raise ValueError("Use the date format YYYY-MM-DD") from None
    today = today_sgt()
    if not today <= day <= today + timedelta(days=BOOKING_WINDOW_DAYS):
        raise ValueError(f"Choose a date from today up to {BOOKING_WINDOW_DAYS} days ahead")
    return day


async def create_payment(ctx: Context, items: list, name: str, email: str) -> dict:
    email = _clean_email(email)
    name = " ".join(str(name or "").split())[:120]
    if not name or not email:
        return {"error": "Ask for their name and a valid email first."}
    await run_in_threadpool(ctx.catalog.all_active)
    lines: list[dict] = []
    for raw in items or []:
        item = ctx.catalog.get(str((raw or {}).get("item_id") or ""))
        pdate, ptime = None, (raw or {}).get("time") or None
        if raw.get("date"):
            try:
                pdate = _parse_day(raw["date"])
            except ValueError as exc:
                return {"error": str(exc)}
        try:
            check_line(item, pdate, ptime)
        except ValueError as exc:
            return {"error": f"{(item or {}).get('title', raw.get('item_id'))}: {exc}"}
        lines.append({"item_id": item["id"], "type": item["type"], "title": item["title"], "subtitle": item.get("subtitle", ""),
                      "price_minor": item["price_minor"], "currency": item["currency"],
                      "preferred_date": pdate.isoformat() if pdate else None, "preferred_time": ptime})
    if not lines:
        return {"error": "No items chosen."}
    if len({i["currency"] for i in lines}) != 1:
        return {"error": "These items have different currencies; book them separately."}
    for day in {i["preferred_date"] for i in lines if i["preferred_date"]}:
        taken = set(await run_in_threadpool(ctx.orders.unavailable_slots, day))
        if any(i["preferred_time"] in taken for i in lines if i["preferred_date"] == day):
            return {"error": f"That time on {day} has just been taken. Check availability again."}

    total, currency = sum(i["price_minor"] for i in lines), lines[0]["currency"]
    order = await run_in_threadpool(ctx.orders.create, {
        "user_id": None, "email": email, "customer_name": name, "phone": ctx.phone, "source": "whatsapp",
        "total_minor": total, "currency": currency, **attribution_fields(WHATSAPP)}, lines)
    description = ", ".join(i["title"] for i in lines)
    try:
        link = await ctx.razorpay.create_payment_link(
            total, currency, order["id"], f"My LifeChoices: {description}",
            {"name": name, "email": email, "contact": ctx.phone}, int(time.time()) + LINK_HOURS * 3600,
            {"order_id": order["id"], "channel": "whatsapp_mira"})
    except RazorpayError as exc:
        await run_in_threadpool(ctx.orders.mark_failed, order["id"])
        log_event(_log, "mira payment link failed", {"order_id": order["id"], "error": str(exc)}, level=logging.ERROR)
        return {"error": "Payments are not available right now. Offer to have the team follow up."}
    await run_in_threadpool(ctx.orders.attach_payment_link, order["id"], link.get("id", ""))
    log_event(_log, "mira payment link created", {"order_id": order["id"], "total_minor": total, "lines": len(lines)})
    return {"payment_link": link.get("short_url"), "total": money(total, currency), "order_number": receipt_number(order["id"]),
            "expires_in_hours": LINK_HOURS, "confirmation": "sent by email once paid"}


async def save_retreat_enquiry(ctx: Context, name: str, message: str, email: str = "", preferred_dates: str = "",
                               guests: int | None = None, room: str = "", language: str = "") -> dict:
    from app.modules.enquiries.router import _send_emails  # same emails as the website form

    row = {"name": " ".join(str(name).split())[:120], "email": _clean_email(email), "phone": ctx.phone, "country": "",
           "language": str(language)[:20], "preferred_dates": str(preferred_dates)[:120],
           "guests": guests if isinstance(guests, int) and 1 <= guests <= 50 else None,
           "room": room if room in ("", "twin", "private", "unsure") else "", "message": str(message)[:3000],
           "marketing_consent": False, "source": "mira", "contact_consent": True, "consent_text": CONSENT,
           **attribution_fields(WHATSAPP)}
    enquiry = await run_in_threadpool(ctx.enquiries.create, row)
    log_event(_log, "mira retreat enquiry", {"enquiry_id": enquiry["id"]})
    await _send_emails(ctx.enquiries, enquiry, bool(row["email"]))
    return {"saved": True, "next": "Siddharth ji and the retreat team will reply"}


async def save_lead(ctx: Context, name: str, note: str, email: str = "") -> dict:
    row = {"name": " ".join(str(name).split())[:120], "email": _clean_email(email), "phone": ctx.phone, "form": "whatsapp_mira",
           "contact_consent": True, "marketing_consent": False, "consent_text": CONSENT,
           "admin_notes": "From Mira on WhatsApp: " + " ".join(str(note).split())[:500], **attribution_fields(WHATSAPP)}
    lead = await run_in_threadpool(ctx.leads.create, row)
    log_event(_log, "mira lead saved", {"lead_id": lead["id"]})
    return {"saved": True}


async def handover_to_sharan(ctx: Context, reason: str) -> dict:
    ctx.handed_over = True
    reason = " ".join(str(reason).split())[:300]
    html = (f"<p>Mira passed a WhatsApp chat to you.</p><p><b>Reason:</b> {escape(reason)}</p>"
            f"<p><b>Their WhatsApp:</b> {escape(ctx.phone)}</p><p>Please reply from your WhatsApp Business app. "
            f"Mira stays quiet in this chat while you talk with them.</p>")
    for to in settings.retreat_notify_list:
        try:
            await send_email(to=to, subject="WhatsApp: a customer would like to talk with you", html=html, kind="mira-handover")
        except Exception as exc:
            log_event(_log, "mira handover email failed", {"error": type(exc).__name__}, level=logging.ERROR)
    log_event(_log, "mira handover", {})
    return {"handed_over": True}


RUN = {"list_offers": list_offers, "check_availability": check_availability, "create_payment": create_payment,
       "save_retreat_enquiry": save_retreat_enquiry, "save_lead": save_lead, "handover_to_sharan": handover_to_sharan}


async def run_tool(ctx: Context, name: str, args: dict) -> dict:
    fn = RUN.get(name)
    if fn is None:
        return {"error": f"Unknown tool {name}"}
    try:
        return await fn(ctx, **(args or {}))
    except TypeError:
        return {"error": "Missing or wrong details for this tool."}
    except Exception as exc:  # a tool failure must not drop the customer's message
        log_event(_log, "mira tool failed", {"tool": name, "error": type(exc).__name__}, level=logging.ERROR)
        return {"error": "Something went wrong. Offer to have the team follow up."}
