"""Session scheduling rules shared by the cart and booking flows (times are Singapore time)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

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
    return {s for s in SLOTS if datetime.combine(day, datetime.strptime(s, "%I:%M %p").time(), TIMEZONE) <= now}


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
