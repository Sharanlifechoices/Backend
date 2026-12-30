"""Mira's chat memory (mira_messages, migration 0020) and the 'has Sharan replied himself?' check."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.scheduling import today_sgt
from app.core.supabase_client import get_service_client
from app.modules.mira.access import same_person

HISTORY_TURNS = 30  # messages Mira re-reads each time (both sides)
HISTORY_WINDOW = timedelta(days=7)
OPEN_CHAT = timedelta(days=3)  # after this long without Mira, they start again from an "Ask Mira" link


def _booking(row: dict) -> dict:
    order = (row.get("order_items") or {}).get("orders") or {}
    return {**{k: v for k, v in row.items() if k != "order_items"}, "timezone": order.get("timezone") or "",
            "reminder_ticked": bool(order.get("reminder"))}


def slot_key(booking: dict) -> str:
    return f"{booking['booking_date']} {booking['slot']}"


_SELECT = "*, order_items(orders(timezone:attribution->>timezone, reminder:attribution->>whatsapp_reminder))"


class MiraRepo:
    def __init__(self) -> None:
        self._db = get_service_client()

    def history(self, contact: str) -> list[dict]:
        since = (datetime.now(timezone.utc) - HISTORY_WINDOW).isoformat()
        rows = (
            self._db.table("mira_messages").select("role, content").eq("contact", contact).gte("created_at", since)
            .order("created_at", desc=True).limit(HISTORY_TURNS).execute().data
        )
        return list(reversed(rows))

    def add(self, contact: str, role: str, content) -> None:
        self._db.table("mira_messages").insert({"contact": contact, "role": role, "content": content}).execute()

    def sharan_replied_since(self, contact: str, since: datetime) -> bool:
        """True if Sharan wrote to this person from the WhatsApp Business app (Telnyx 'echo' events)."""
        rows = (
            self._db.table("whatsapp_events").select("event_id").eq("contact", contact).eq("origin", "phone_app")
            .gte("occurred_at", since.isoformat()).limit(1).execute().data
        )
        return bool(rows)

    def chat_is_open(self, contact: str) -> bool:
        """True if Mira wrote to this person in the last few days, so she may carry on without the link."""
        since = (datetime.now(timezone.utc) - OPEN_CHAT).isoformat()
        rows = (
            self._db.table("mira_messages").select("id").eq("contact", contact).eq("role", "assistant")
            .gte("created_at", since).limit(1).execute().data
        )
        return bool(rows)

    def coming_bookings(self, phone: str) -> list[dict]:
        """This WhatsApp number's own sessions from today on (Singapore date), soonest first."""
        rows = (
            self._db.table("bookings").select(_SELECT)
            .gte("booking_date", today_sgt().isoformat()).neq("status", "cancelled").order("booking_date").execute().data
        )
        return [_booking(r) for r in rows if same_person(phone, r.get("phone") or "")]

    def bookings_on(self, days: list[str]) -> list[dict]:
        rows = self._db.table("bookings").select(_SELECT).in_("booking_date", days).neq("status", "cancelled").execute().data
        return [_booking(r) for r in rows]

    def claim_reminder(self, booking: dict) -> bool:
        """True for one run only, and only if the session was not moved, cancelled or already reminded meanwhile."""
        rows = (
            self._db.table("bookings").update({"reminded_for": slot_key(booking)})
            .match({"id": booking["id"], "booking_date": booking["booking_date"], "slot": booking["slot"]})
            .neq("status", "cancelled").neq("reminded_for", slot_key(booking)).execute().data
        )
        return bool(rows)

    def release_reminder(self, booking: dict) -> None:
        self._db.table("bookings").update({"reminded_for": ""}).eq("id", booking["id"]).execute()

    def set_reminder(self, booking_id: str, wanted: bool) -> None:
        self._db.table("bookings").update({"whatsapp_ok": wanted}).eq("id", booking_id).execute()

    def set_coming(self, booking: dict) -> None:
        self._db.table("bookings").update({"coming_for": slot_key(booking)}).eq("id", booking["id"]).execute()

    def _others(self, booking_id: str, day: str, slot: str) -> list[dict]:
        return (
            self._db.table("bookings").select("id, status, created_at").eq("booking_date", day).eq("slot", slot)
            .neq("status", "cancelled").neq("id", booking_id).execute().data
        )

    def confirm(self, booking: dict) -> bool:
        """Confirms a paid booking. False when two people paid for the same time and the other one was first."""
        if booking["status"] == "confirmed":
            return True
        others = self._others(booking["id"], booking["booking_date"], booking["slot"])
        if any(o["status"] == "confirmed" or o["created_at"] < booking["created_at"] for o in others):
            return False
        self._db.table("bookings").update({"status": "confirmed"}).eq("id", booking["id"]).eq("status", "pending").execute()
        return True

    def move(self, booking: dict, day: str, slot: str) -> bool:
        """Moves a booking to another time and confirms it. False (and nothing changed) if somebody took that time meanwhile."""
        old = {"booking_date": booking["booking_date"], "slot": booking["slot"], "status": booking["status"]}
        moved = (
            self._db.table("bookings").update({"booking_date": day, "slot": slot, "status": "confirmed"})
            .match({"id": booking["id"], **old}).execute().data
        )
        if not moved:
            return False
        if self._others(booking["id"], day, slot):  # checked after the write, so two people can never share a time
            self._db.table("bookings").update(old).eq("id", booking["id"]).execute()
            return False
        if booking.get("order_item_id"):  # the customer's profile and a re-sent receipt read the time from here
            (self._db.table("order_items").update({"preferred_date": day, "preferred_time": slot})
             .eq("id", booking["order_item_id"]).execute())
        return True

    def save_details(self, booking_id: str, details: dict) -> None:
        self._db.table("bookings").update({"reading_details": details}).eq("id", booking_id).execute()

    def birth_date_on_file(self, user_id: str | None) -> str:
        """The date of birth from the buyer's own website account."""
        if not user_id:
            return ""
        rows = self._db.table("profiles").select("dob").eq("user_id", user_id).limit(1).execute().data
        return str((rows[0].get("dob") if rows else "") or "")

    def handed_over_since(self, contact: str, since: datetime) -> bool:
        rows = (
            self._db.table("mira_messages").select("id").eq("contact", contact).eq("role", "assistant")
            .contains("content", {"handover": True}).gte("created_at", since.isoformat()).limit(1).execute().data
        )
        return bool(rows)


def get_mira_repo() -> MiraRepo:
    return MiraRepo()
