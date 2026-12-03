"""whatsapp_events / whatsapp_contacts (migration 0019), service-role client."""

from __future__ import annotations

from app.core.supabase_client import get_service_client


class WhatsAppRepo:
    def __init__(self) -> None:
        self._db = get_service_client()

    def save(self, event: dict) -> None:
        # Retries from Telnyx carry the same event id: ignore them.
        self._db.table("whatsapp_events").upsert(event, on_conflict="event_id", ignore_duplicates=True).execute()
        if event["direction"] == "in":
            self._db.table("whatsapp_contacts").upsert(
                {"contact": event["contact"], "first_seen": event["occurred_at"]}, on_conflict="contact", ignore_duplicates=True,
            ).execute()


def get_whatsapp_repo() -> WhatsAppRepo:
    return WhatsAppRepo()
