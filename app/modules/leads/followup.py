"""One follow-up rule for every lead (retreat enquiries and Contact Us leads of every form).

The same four steps are used everywhere: new, replied, customer, closed. Retreat enquiries store "customer"
as "booked" (migration 0016), which common_status() translates.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from app.core.dates import parse_ts

STEPS = ("new", "replied", "customer", "closed")
WAIT_LIMIT = timedelta(hours=24)

# What a free reading app user did, in the words of the lead's note (see leads/router.py AppDetails.note).
APP_ACTIONS = {"pdf": "downloaded the summary PDF", "whatsapp": "sent the reading on WhatsApp",
               "deep_reading": "asked for a deeper reading"}


def common_status(status: str | None) -> str:
    return "customer" if status == "booked" else (status or "new")


def wants_reply(row: dict) -> bool:
    """Is this person expecting an answer? Everyone who wrote to us is. Someone who only downloaded a PDF from
    the free reading app or the tarot game, or a sketch from the Soulmate Sketch page, is not; a deeper-reading
    request or a WhatsApp message is.
    Retreat enquiries have no `form`."""
    form = row.get("form") or ""
    if form in ("tarot_app", "soulmate_sketch"):
        return False
    if form == "numbersayso_app":
        note = row.get("admin_notes") or ""
        return APP_ACTIONS["whatsapp"] in note or APP_ACTIONS["deep_reading"] in note
    return True


def is_waiting(row: dict, now: datetime) -> bool:
    """Still marked new more than 24 hours after they asked."""
    asked = parse_ts(row.get("created_at"))
    return common_status(row.get("status")) == "new" and wants_reply(row) and asked is not None and asked < now - WAIT_LIMIT
