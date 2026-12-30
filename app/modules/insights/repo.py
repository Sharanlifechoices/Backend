"""Read-only data access for the Insights tab (service-role client).

Only the columns the charts need are read (emails only to count each person once), and only totals leave the back office: no name, email,
phone or date of birth is ever part of the /admin/insights response.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from postgrest.exceptions import APIError

from app.core.supabase_client import get_service_client

_PAGE = 1000


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


class InsightsRepo:
    def __init__(self) -> None:
        self._db = get_service_client()
        self.has_lead_sources = True   # migration 0018 columns present
        self.has_contact_leads = True  # migration 0018 table present

    def _all(self, build) -> list[dict]:
        rows: list[dict] = []
        while True:
            page = build().range(len(rows), len(rows) + _PAGE - 1).execute().data
            rows.extend(page)
            if len(page) < _PAGE:
                return rows

    def _with_channel(self, table: str, cols: str, build) -> list[dict]:
        """Read `cols, channel, campaign` (the utm_campaign) and `landing` (the first page, for its language) from the stored first visit; before migration 0018
        the columns are missing, so read without them."""
        try:
            return self._all(lambda: build(self._db.table(table).select(f"{cols}, channel, campaign:attribution->>campaign, landing:attribution->>landing")))
        except APIError:
            self.has_lead_sources = False
            return self._all(lambda: build(self._db.table(table).select(cols)))

    # -- people -----------------------------------------------------------------------------
    def profiles(self) -> list[dict]:
        """All accounts (for completeness, birthdays and karmic numbers) with the flags the charts need."""
        return self._with_channel(
            "profiles", "user_id, email, full_name, phone, dob, email_verified, is_unsubscribed, created_at",
            lambda q: q.order("created_at"),
        )

    def enquiries(self, since: datetime) -> list[dict]:
        return self._with_channel(
            "retreat_enquiries", "id, email, created_at, status, source", lambda q: q.gte("created_at", _iso(since)).order("created_at"),
        )

    def enquiry_status(self) -> list[dict]:
        return self._all(lambda: self._db.table("retreat_enquiries").select("status, created_at").order("created_at"))

    def contact_leads(self, since: Optional[datetime] = None) -> list[dict]:
        def build():
            q = self._db.table("contact_leads").select("id, email, created_at, status, dob, channel, form, campaign:attribution->>campaign, landing:attribution->>landing")
            return (q.gte("created_at", _iso(since)) if since else q).order("created_at")
        try:
            return self._all(build)
        except APIError:
            self.has_contact_leads = False
            return []

    def new_leads(self) -> list[dict]:
        """Contact Us leads still marked new, with the note that says what a free reading user asked for."""
        try:
            return self._all(lambda: self._db.table("contact_leads").select("created_at, status, form, admin_notes").eq("status", "new").order("id"))
        except APIError:
            return []

    # -- money ------------------------------------------------------------------------------
    def orders(self, since: datetime) -> list[dict]:
        return self._with_channel(
            "orders", "id, user_id, email, status, total_minor, currency, created_at, paid_at, order_items(item_id, type, price_minor, currency)",
            lambda q: q.gte("created_at", _iso(since)).order("created_at"),
        )

    # -- messages ---------------------------------------------------------------------------
    def email_log(self, since: datetime) -> list[dict]:
        return self._all(lambda: self._db.table("email_log").select("kind, status, dedupe_key, created_at").gte("created_at", _iso(since)).order("created_at"))

    def last_job_run(self) -> Optional[dict]:
        """The daily job's newest "I ran" marker (email_log kind job-daily), or None."""
        rows = (self._db.table("email_log").select("status, created_at").eq("kind", "job-daily")
                .order("created_at", desc=True).limit(1).execute().data)
        return rows[0] if rows else None

    # -- WhatsApp (migration 0019) ------------------------------------------------------------
    def whatsapp_events(self, since: datetime) -> Optional[list[dict]]:
        """None when the tables do not exist yet (migration 0019 not run)."""
        try:
            return self._all(lambda: self._db.table("whatsapp_events").select("occurred_at, direction, origin, contact")
                             .gte("occurred_at", _iso(since)).order("occurred_at"))
        except APIError:
            return None

    def whatsapp_new_contacts(self, since: datetime) -> list[dict]:
        try:
            return self._all(lambda: self._db.table("whatsapp_contacts").select("contact, first_seen")
                             .gte("first_seen", _iso(since)).order("first_seen"))
        except APIError:
            return []

    def known_phones(self) -> list[str]:
        """Phone numbers of accounts, enquiries and Contact Us leads, only to recognise customers on WhatsApp
        (they are hashed straight away and never leave the back office)."""
        out = [p.get("phone") or "" for p in self._all(lambda: self._db.table("profiles").select("phone").neq("phone", "").order("user_id"))]
        out += [r.get("phone") or "" for r in self._all(lambda: self._db.table("retreat_enquiries").select("phone").neq("phone", "").order("id"))]
        try:
            out += [r.get("phone") or "" for r in self._all(lambda: self._db.table("contact_leads").select("phone").neq("phone", "").order("id"))]
        except APIError:
            pass
        return [p for p in out if p]

    def newsletters(self, since: datetime) -> list[dict]:
        return self._db.table("newsletters").select("id, status, sent_count, failed_count, started_at").gte("started_at", _iso(since)).execute().data


def get_insights_repo() -> InsightsRepo:
    return InsightsRepo()
