"""Session scheduling rules shared by the cart and booking flows (times are Singapore time)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.languages import nice_date, tr

TIMEZONE = ZoneInfo("Asia/Singapore")
# Sharan's reading hours (2026-12-30): Tuesdays and Thursdays only, every other day closed.
SLOTS = ["1:00 AM", "3:00 AM", "11:00 AM", "1:00 PM", "3:00 PM", "5:00 PM", "7:00 PM", "10:00 PM"]
OPEN_WEEKDAYS = (1, 3)  # Monday is 0
_RETIRED_SLOTS = {"2:00 PM", "9:00 PM"}  # only in the timetable used before 2026-12-30
BOOKING_WINDOW_DAYS = 30


def today_sgt() -> date:
    return datetime.now(TIMEZONE).date()


def is_open_day(day: date) -> bool:
    return day.weekday() in OPEN_WEEKDAYS


def current_blocks(blocked_slots: list[str]) -> list[str]:
    """Blocks saved for a day. A row naming a retired time was saved for the old timetable, so it no longer counts."""
    return [] if _RETIRED_SLOTS & set(blocked_slots) else blocked_slots


def closed_slots(day: date, now: datetime | None = None) -> set[str]:
    """Slots nobody can book whatever the admin settings: closed weekdays, and times already past today."""
    if not is_open_day(day):
        return set(SLOTS)
    now = now or datetime.now(TIMEZONE)
    return {s for s in SLOTS if slot_start(day, s) <= now}


def validate_preferred_slot(preferred_date: date | None, preferred_time: str | None, today: date | None = None) -> None:
    """Raises ValueError with a user-facing message if the date/time is missing or out of range."""
    today = today or today_sgt()
    if preferred_date is None or not preferred_time:
        raise ValueError("Please choose a preferred date and time for this session")
    if preferred_time not in SLOTS:
        raise ValueError("Please choose one of the available time slots")
    if preferred_date < today:
        raise ValueError("The preferred date cannot be in the past")
    if preferred_date > today + timedelta(days=BOOKING_WINDOW_DAYS):
        raise ValueError(f"Sessions can be booked up to {BOOKING_WINDOW_DAYS} days ahead")
    if not is_open_day(preferred_date):
        raise ValueError("Readings are on Tuesdays and Thursdays. Please choose one of those days")


def known_timezone(name: object) -> str:
    """`name` if it is a real time zone such as "Europe/London", else ""."""
    try:
        return str(name) if name and ZoneInfo(str(name)) else ""
    except (ValueError, OSError, KeyError):
        return ""


def slot_start(day: date, slot: str) -> datetime:
    return datetime.combine(day, datetime.strptime(slot, "%I:%M %p").time(), TIMEZONE)


def customer_time(day: date, slot: str, timezone: str, lang: str = "en") -> str:
    """The same moment on the customer's own clock ("Mon 04 Jan 2027, 5:00 PM in London"); "" if unknown or the same as Singapore's."""
    if not known_timezone(timezone):
        return ""
    start = slot_start(day, slot)
    local = start.astimezone(ZoneInfo(timezone))
    if local.utcoffset() == start.utcoffset():
        return ""
    clock = local.strftime("%I:%M %p").lstrip("0")
    return tr(lang, "{day}, {time} in {city}", day=nice_date(local.date(), lang), time=clock, city=timezone.split("/")[-1].replace("_", " "))


def both_times(day: date, slot: str, timezone: str) -> str:
    """"Tue 05 Jan 2027, 1:00 AM Singapore time (Mon 04 Jan 2027, 5:00 PM in London)"."""
    theirs = customer_time(day, slot, timezone)
    return f"{day.strftime('%a %d %b %Y')}, {slot} Singapore time" + (f" ({theirs})" if theirs else "")
