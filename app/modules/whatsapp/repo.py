"""whatsapp_events / whatsapp_contacts (migration 0019), service-role client."""

from __future__ import annotations

from app.core.supabase_client import get_service_client


class WhatsAppRepo:
    def __init__(self) -> None:
        self._db = get_service_client()

    def save(self, event: dict) -> bool:
        """Returns True for a new event, False for a retry of one we already have."""
        # Retries from Telnyx carry the same event id: ignore them.
        rows = self._db.table("whatsapp_events").upsert(event, on_conflict="event_id", ignore_duplicates=True).execute().data
        if event["direction"] == "in":
            self._db.table("whatsapp_contacts").upsert(
                {"contact": event["contact"], "first_seen": event["occurred_at"]}, on_conflict="contact", ignore_duplicates=True,
            ).execute()
        return bool(rows)


def get_whatsapp_repo() -> WhatsAppRepo:
    return WhatsAppRepo()
