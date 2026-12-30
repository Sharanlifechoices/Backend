"""Mira's chat memory (mira_messages, migration 0020) and the 'has Sharan replied himself?' check."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.scheduling import today_sgt
from app.core.supabase_client import get_service_client
from app.modules.mira.access import same_person

HISTORY_TURNS = 30  # messages Mira re-reads each time (both sides)
HISTORY_WINDOW = timedelta(days=7)
OPEN_CHAT = timedelta(days=3)  # after this long without Mira, they start again from an "Ask Mira" link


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
            self._db.table("bookings").select("service_title, booking_date, slot, status, phone")
            .gte("booking_date", today_sgt().isoformat()).neq("status", "cancelled").order("booking_date").execute().data
        )
        return [r for r in rows if same_person(phone, r.get("phone") or "")]

    def handed_over_since(self, contact: str, since: datetime) -> bool:
        rows = (
            self._db.table("mira_messages").select("id").eq("contact", contact).eq("role", "assistant")
            .contains("content", {"handover": True}).gte("created_at", since.isoformat()).limit(1).execute().data
        )
        return bool(rows)


def get_mira_repo() -> MiraRepo:
    return MiraRepo()
