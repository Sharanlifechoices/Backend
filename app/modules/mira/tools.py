"""What Mira can do on WhatsApp: read the sessions and the open times, create a payment link for one session, show a
person their own booking, move it, collect the birth details for the reading, and pass the chat to Sharan. Every tool returns a small dict that goes back to the model."""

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
from app.core.scheduling import (
    BOOKING_WINDOW_DAYS, SLOTS, both_times, closed_slots, customer_time, is_open_day, known_timezone, slot_start,
    today_sgt,
)
from app.modules.cart.rules import check_line
from app.modules.catalog.repo import CatalogRepo
from app.modules.orders.razorpay import RazorpayClient, RazorpayError
from app.modules.orders.repo import OrdersRepo
from app.modules.orders.service import money, receipt_number

_log = logging.getLogger("mira")
LINK_MINUTES = 30  # short, because an unpaid link does not hold the time for anyone (Razorpay's minimum is 15)
_NOT_THEIRS = {"error": "No coming booking with that id under this WhatsApp number. Use my_booking."}
DAYS_SHOWN = 4  # open days returned when no date is asked for
WHATSAPP = Attribution(source="whatsapp", medium="mira")
_email = TypeAdapter(EmailStr)
READING_FIELDS = ("name", "birth_date", "birth_time", "birth_place")

_TIMEZONE = {"type": "string", "description": "the person's own time zone as an IANA name, e.g. Europe/London"}
_DATE = {"type": "string", "description": "YYYY-MM-DD, the Singapore date"}
_BOOKING_ID = {"type": "string", "description": "from my_booking"}
TOOLS: list[dict] = [
    {"name": "list_sessions", "description": "SharanJi's one-to-one sessions with live prices. Use before quoting any price.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "open_times",
     "description": (f"Open session times on both clocks. Without a date: the next {DAYS_SHOWN} days that have open times. "
                     "Ask where the person is first."),
     "input_schema": {"type": "object", "properties": {"timezone": _TIMEZONE, "date": _DATE}, "required": ["timezone"]}},
    {"name": "create_payment",
     "description": "Create the booking and its payment link, once the person has confirmed the session, day and time.",
     "input_schema": {"type": "object", "properties": {
         "item_id": {"type": "string", "description": "from list_sessions"}, "date": _DATE,
         "time": {"type": "string", "enum": SLOTS, "description": "Singapore time, from open_times"},
         "timezone": _TIMEZONE, "name": {"type": "string"}, "email": {"type": "string"}},
         "required": ["item_id", "date", "time", "timezone", "name", "email"]}},
    {"name": "my_booking", "description": "The coming sessions booked with this person's own WhatsApp number.",
     "input_schema": {"type": "object", "properties": {"timezone": _TIMEZONE}}},
    {"name": "move_booking",
     "description": "Move one of this person's own bookings to another open time, once they have confirmed the new day and time.",
     "input_schema": {"type": "object", "properties": {
         "booking_id": _BOOKING_ID, "date": _DATE,
         "time": {"type": "string", "enum": SLOTS, "description": "Singapore time, from open_times"}, "timezone": _TIMEZONE},
         "required": ["booking_id", "date", "time"]}},
    {"name": "set_reminder", "description": "Turn the WhatsApp reminder one hour before a session on or off, only as the person asked or agreed.",
     "input_schema": {"type": "object", "properties": {"booking_id": _BOOKING_ID, "wanted": {"type": "boolean"}},
                      "required": ["booking_id", "wanted"]}},
    {"name": "confirm_coming", "description": "Note that the person said yes, they are coming to this session.",
     "input_schema": {"type": "object", "properties": {"booking_id": _BOOKING_ID}, "required": ["booking_id"]}},
    {"name": "save_reading_details",
     "description": "Save the details SharanJi needs for the reading. Send only what the person told you; call it again for the rest.",
     "input_schema": {"type": "object", "properties": {
         "booking_id": _BOOKING_ID, "name": {"type": "string", "description": "full name of the person the reading is for"},
         "birth_date": {"type": "string", "description": "YYYY-MM-DD"},
         "birth_time": {"type": "string", "description": "as they said it, e.g. 4:30 AM, or 'not known'"},
         "birth_place": {"type": "string", "description": "town and country"}}, "required": ["booking_id"]}},
    {"name": "pass_to_sharan",
     "description": "Pass the chat to SharanJi's team. Mira stops replying to this person afterwards.",
     "input_schema": {"type": "object", "properties": {"reason": {"type": "string"}}, "required": ["reason"]}},
]


@dataclass
class Context:
    phone: str
    catalog: CatalogRepo
    orders: OrdersRepo
    razorpay: RazorpayClient
    mira: Any  # MiraRepo
    handed_over: bool = field(default=False)


def _clean_email(v) -> str:
    try:
        return str(_email.validate_python(str(v or "").strip())).lower()
    except ValidationError:
        return ""


async def _sessions(ctx: Context) -> dict[str, dict]:
    items = await run_in_threadpool(ctx.catalog.all_active)
    return {i["id"]: i for i in items if i["requires_schedule"] and i.get("price_minor") is not None}


async def list_sessions(ctx: Context) -> dict:
    return {"sessions": [{"item_id": i["id"], "title": i["title"], "about": i.get("description") or "",
                          "price": money(i["price_minor"], i["currency"])} for i in (await _sessions(ctx)).values()]}


async def _free(ctx: Context, day: date) -> list[str]:
    closed = {*closed_slots(day), *await run_in_threadpool(ctx.orders.unavailable_slots, day.isoformat())}
    return [s for s in SLOTS if s not in closed]


def _parse_day(value: str) -> date:
    try:
        day = date.fromisoformat(str(value).strip())
    except ValueError:
        raise ValueError("Use the date format YYYY-MM-DD") from None
    today = today_sgt()
    if not today <= day <= today + timedelta(days=BOOKING_WINDOW_DAYS):
        raise ValueError(f"Choose a date from today up to {BOOKING_WINDOW_DAYS} days ahead")
    if not is_open_day(day):
        raise ValueError("Sessions are only on Tuesdays and Thursdays, Singapore time")
    return day


async def open_times(ctx: Context, timezone: str, date: str = "") -> dict:  # noqa: A002 - tool argument name
    zone = known_timezone(timezone)
    if not zone:
        return {"error": "Unknown time zone. Ask which city they are in and use its IANA name."}
    if date:
        try:
            days = [_parse_day(date)]
        except ValueError as exc:
            return {"error": str(exc)}
    else:
        days = [d for d in (today_sgt() + timedelta(days=n) for n in range(BOOKING_WINDOW_DAYS + 1)) if is_open_day(d)]
    out: list[dict] = []
    for day in days:
        free = await _free(ctx, day)
        if free or date:
            out.append({"date": day.isoformat(), "singapore_day": day.strftime("%a %d %b %Y"), "open": [
                {"time": s, "their_time": customer_time(day, s, zone) or "same as Singapore"} for s in free]})
        if len(out) == DAYS_SHOWN:
            break
    return {"days": out}


async def create_payment(ctx: Context, item_id: str, date: str, time: str, timezone: str, name: str, email: str) -> dict:  # noqa: A002
    email, name = _clean_email(email), " ".join(str(name or "").split())[:120]
    if not name or not email:
        return {"error": "Ask for their name and a valid email first."}
    zone = known_timezone(timezone)
    if not zone:
        return {"error": "Unknown time zone. Ask which city they are in and use its IANA name."}
    item = (await _sessions(ctx)).get(str(item_id))
    if item is None:
        return {"error": "Choose one of the sessions from list_sessions."}
    try:
        day = _parse_day(date)
        check_line(item, day, time)
    except ValueError as exc:
        return {"error": str(exc)}
    if time not in await _free(ctx, day):
        return {"error": "That time is no longer open. Use open_times again."}

    origin = attribution_fields(WHATSAPP)
    origin["attribution"] = {**origin["attribution"], "timezone": zone}  # the receipt email then shows both times too
    total, currency = item["price_minor"], item["currency"]
    line = {"item_id": item["id"], "type": item["type"], "title": item["title"], "subtitle": item.get("subtitle", ""),
            "price_minor": total, "currency": currency, "preferred_date": day.isoformat(), "preferred_time": time}
    order = await run_in_threadpool(ctx.orders.create, {
        "user_id": None, "email": email, "customer_name": name, "phone": ctx.phone, "source": "whatsapp",
        "total_minor": total, "currency": currency, **origin}, [line])
    try:
        link = await ctx.razorpay.create_payment_link(
            total, currency, order["id"], f"My LifeChoices: {item['title']}",
            {"name": name, "email": email, "contact": ctx.phone}, _now() + LINK_MINUTES * 60,
            {"order_id": order["id"], "channel": "whatsapp_mira"})
    except RazorpayError as exc:
        await run_in_threadpool(ctx.orders.mark_failed, order["id"])
        log_event(_log, "mira payment link failed", {"order_id": order["id"], "error": str(exc)}, level=logging.ERROR)
        return {"error": "Payments are not available right now. Offer to pass them to SharanJi's team."}
    await run_in_threadpool(ctx.orders.attach_payment_link, order["id"], link.get("id", ""))
    log_event(_log, "mira payment link created", {"order_id": order["id"], "total_minor": total})
    return {"payment_link": link.get("short_url"), "total": money(total, currency), "session": item["title"],
            "when": both_times(day, time, zone), "order_number": receipt_number(order["id"]),
            "link_works_for_minutes": LINK_MINUTES}


def _now() -> int:
    return int(time.time())  # create_payment has an argument called `time`


async def _booking(ctx: Context, booking_id: str) -> dict | None:
    """A coming booking of this person's own number, never anyone else's."""
    rows = await run_in_threadpool(ctx.mira.coming_bookings, ctx.phone)
    return next((r for r in rows if r["id"] == str(booking_id)), None)


def _when(booking: dict, timezone: str = "") -> str:
    return both_times(date.fromisoformat(str(booking["booking_date"])), booking["slot"], known_timezone(timezone) or booking.get("timezone", ""))


async def _details(ctx: Context, booking: dict) -> dict:
    """What is on file for the reading, filled up from the booking and the buyer's own account."""
    saved = {k: v for k, v in (booking.get("reading_details") or {}).items() if v}
    if not saved.get("name") and booking.get("name"):
        saved["name"] = booking["name"]
    # The account's birthday is the buyer's, so it only counts while the reading is for the buyer.
    if not saved.get("birth_date") and saved.get("name") == booking.get("name"):
        born = await run_in_threadpool(ctx.mira.birth_date_on_file, booking.get("user_id"))
        if born:
            saved["birth_date"] = born
    return saved


def _missing(details: dict) -> list[str]:
    return [k for k in READING_FIELDS if not details.get(k)]


async def my_booking(ctx: Context, timezone: str = "") -> dict:
    out = []
    for r in await run_in_threadpool(ctx.mira.coming_bookings, ctx.phone):
        ok = await run_in_threadpool(ctx.mira.confirm, r)
        details = await _details(ctx, r)
        out.append({"booking_id": r["id"], "session": r["service_title"], "booked_by": r.get("name") or "", "when": _when(r, timezone),
                    "status": "confirmed" if ok else "paid, but someone else paid for this time first: apologise and help them move to another open time",
                    "reading_is_for": details.get("name", ""), "still_needed_for_the_reading": _missing(details), "whatsapp_reminder": _reminder(r)})
    return {"coming_sessions": out}


def _reminder(booking: dict) -> str:
    if not settings.mira_reminders_enabled:
        return "not available"
    if booking.get("whatsapp_ok") is None and not booking.get("reminder_ticked"):
        return "not asked yet"
    return "on" if booking.get("whatsapp_ok") is not False else "off"


async def set_reminder(ctx: Context, booking_id: str, wanted: bool) -> dict:
    booking = await _booking(ctx, booking_id)
    if booking is None:
        return _NOT_THEIRS
    if wanted and not settings.mira_reminders_enabled:
        return {"error": "Reminders are not available yet. Don't promise one."}
    await run_in_threadpool(ctx.mira.set_reminder, booking["id"], bool(wanted))
    return {"whatsapp_reminder": "on, one hour before" if wanted else "off"}


async def confirm_coming(ctx: Context, booking_id: str) -> dict:
    booking = await _booking(ctx, booking_id)
    if booking is None:
        return _NOT_THEIRS
    await run_in_threadpool(ctx.mira.set_coming, booking)
    return {"noted": True, "when": _when(booking)}


async def move_booking(ctx: Context, booking_id: str, date: str, time: str, timezone: str = "") -> dict:  # noqa: A002
    booking = await _booking(ctx, booking_id)
    if booking is None:
        return _NOT_THEIRS
    if _started(booking):
        return {"error": "That session has already started, so it can't be moved here. Offer to pass them to SharanJi's team."}
    try:
        day = _parse_day(date)
    except ValueError as exc:
        return {"error": str(exc)}
    if (day.isoformat(), time) == (str(booking["booking_date"]), booking["slot"]):
        return {"error": "That is the time they already have."}
    if time not in await _free(ctx, day) or not await run_in_threadpool(ctx.mira.move, booking, day.isoformat(), time):
        return {"error": "That time is no longer open, and their booking is unchanged. Use open_times again."}
    before, now = _when(booking, timezone), _when({**booking, "booking_date": day.isoformat(), "slot": time}, timezone)
    await _tell_team("WhatsApp: a session was moved to a new time", "mira-moved",
                     f"<p>Mira moved a session for {escape(booking.get('name') or 'a customer')} ({escape(ctx.phone)}).</p>"
                     f"<p>{escape(booking['service_title'])}</p><p><b>New time:</b> {escape(now)}<br><b>Old time:</b> {escape(before)}</p>"
                     "<p>The old time is open again. Nothing for you to do.</p>")
    log_event(_log, "mira moved a booking", {"booking_id": booking["id"]})
    return {"moved": True, "status": "confirmed", "new_time": now, "old_time": before}


def _started(booking: dict) -> bool:
    return slot_start(date.fromisoformat(str(booking["booking_date"])), booking["slot"]).timestamp() <= _now()


async def save_reading_details(ctx: Context, booking_id: str, name: str = "", birth_date: str = "", birth_time: str = "",
                               birth_place: str = "") -> dict:
    booking = await _booking(ctx, booking_id)
    if booking is None:
        return _NOT_THEIRS
    if birth_date:
        try:
            born = date.fromisoformat(birth_date.strip())
        except ValueError:
            return {"error": "Use the date format YYYY-MM-DD for the birth date."}
        if not date(1900, 1, 1) <= born <= today_sgt():
            return {"error": "That birth date can't be right. Ask them to check it."}
        birth_date = born.isoformat()
    given = {k: " ".join(str(v).split())[:120] for k, v in
             (("name", name), ("birth_date", birth_date), ("birth_time", birth_time), ("birth_place", birth_place))}
    # A new name first: a birthday from the buyer's account must not land on somebody else's reading.
    base = {**(booking.get("reading_details") or {}), **{k: v for k, v in given.items() if v}}
    details = await _details(ctx, {**booking, "reading_details": base})
    await run_in_threadpool(ctx.mira.save_details, booking["id"], details)
    log_event(_log, "mira saved reading details", {"booking_id": booking["id"], "missing": len(_missing(details))})
    return {"saved": True, "still_needed_for_the_reading": _missing(details)}


async def _tell_team(subject: str, kind: str, html: str) -> None:
    for to in settings.mira_notify_list:
        try:
            await send_email(to=to, subject=subject, html=html, kind=kind)
        except Exception as exc:
            log_event(_log, "mira team email failed", {"kind": kind, "error": type(exc).__name__}, level=logging.ERROR)


async def pass_to_sharan(ctx: Context, reason: str) -> dict:
    ctx.handed_over = True
    reason = " ".join(str(reason).split())[:300]
    html = (f"<p>Mira passed a WhatsApp chat to you.</p><p><b>Reason:</b> {escape(reason)}</p>"
            f"<p><b>Their WhatsApp:</b> {escape(ctx.phone)}</p><p>Please reply from WhatsApp on your phone. "
            f"Mira stays quiet in this chat while you talk with them.</p>")
    await _tell_team("WhatsApp: a customer would like to talk with you", "mira-handover", html)
    log_event(_log, "mira handover", {})
    return {"passed_on": True}


RUN = {"list_sessions": list_sessions, "open_times": open_times, "create_payment": create_payment,
       "my_booking": my_booking, "move_booking": move_booking,
       "save_reading_details": save_reading_details, "set_reminder": set_reminder, "confirm_coming": confirm_coming,
       "pass_to_sharan": pass_to_sharan}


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
        return {"error": "Something went wrong. Offer to pass them to SharanJi's team."}
