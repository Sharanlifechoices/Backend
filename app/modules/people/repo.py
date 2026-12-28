"""Read-only data access for the People tab (service-role client)."""

from __future__ import annotations

import logging
from typing import Iterable

from app.core.dates import karmic
from app.core.logging_setup import log_event
from app.core.supabase_client import get_service_client
from app.modules.people.service import dobs_by_email, norm_email

_log = logging.getLogger("people")
_PAGE = 1000

# kind -> (table, columns for the list, unique column used to page safely)
_TABLES = {
    "profiles": ("profiles", "user_id, email, full_name, phone, dob, email_verified, is_unsubscribed, channel, created_at", "user_id"),
    "leads": ("contact_leads", "id, email, name, phone, dob, form, status, admin_notes, channel, created_at", "id"),
    "enquiries": ("retreat_enquiries", "id, email, name, phone, country, status, channel, created_at", "id"),
    "orders": ("orders", "id, email, customer_name, phone, status, total_minor, currency, channel, created_at, paid_at", "id"),
}


class PeopleRepo:
    def __init__(self) -> None:
        self._db = get_service_client()

    def _all(self, build) -> list[dict]:
        rows: list[dict] = []
        while True:
            page = build().range(len(rows), len(rows) + _PAGE - 1).execute().data
            rows.extend(page)
            if len(page) < _PAGE:
                return rows

    def everyone(self) -> dict[str, list[dict]]:
        return {kind: self._all(lambda t=table, c=cols, u=unique: self._db.table(t).select(c).order(u))
                for kind, (table, cols, unique) in _TABLES.items()}

    def person(self, key: str) -> dict[str, list[dict]]:
        """Every record for one person. `key` is an email, or "<kind>:<id>" for a record without one."""
        rows: dict[str, list[dict]] = {k: [] for k in (*_TABLES, "bookings", "emails")}
        if "@" not in key:
            kind, _, row_id = key.partition(":")
            table, _, unique = _TABLES[kind]
            rows[kind] = self._db.table(table).select("*").eq(unique, row_id).limit(1).execute().data
            return rows
        sources = {
            "profiles": ("profiles", _TABLES["profiles"][1], "email"),
            "leads": ("contact_leads", "*", "email"),
            "enquiries": ("retreat_enquiries", "*", "email"),
            "orders": ("orders", "*, order_items(title)", "email"),
            "bookings": ("bookings", "email, service_title, booking_date, slot, status, created_at", "email"),
            "emails": ("email_log", "recipient, kind, status, created_at", "recipient"),
        }
        for kind, (table, cols, field) in sources.items():
            # ilike finds any capitals; characters such as "_" act as wildcards there, so keep exact matches only.
            found = self._db.table(table).select(cols).ilike(field, key).order("created_at", desc=True).limit(_PAGE).execute().data
            rows[kind] = [r for r in found if norm_email(r.get(field)) == key]
        return rows

    def numbers_for(self, emails: Iterable[str]) -> dict[str, int]:
        """email -> number 1-9, for the people whose date of birth we have."""
        wanted = sorted({norm_email(e) for e in emails} - {""})
        profiles: list[dict] = []
        leads: list[dict] = []
        for i in range(0, len(wanted), 100):
            part = wanted[i:i + 100]
            profiles += self._db.table("profiles").select("email, dob").in_("email", part).not_.is_("dob", "null").execute().data
            leads += self._db.table("contact_leads").select("email, dob, created_at").in_("email", part).not_.is_("dob", "null").execute().data
        return {e: n for e, dobs in dobs_by_email(profiles, leads).items() if (n := karmic(dobs[0]))}


def tag_numbers(rows: list[dict], repo: PeopleRepo) -> list[dict]:
    """Add `number` (1-9 or None) to each row: from its own date of birth, else from the same email elsewhere.
    A problem here only loses the tag, never the list."""
    missing = [r["email"] for r in rows if not karmic(r.get("dob")) and r.get("email")]
    known: dict[str, int] = {}
    if missing:
        try:
            known = repo.numbers_for(missing)
        except Exception as exc:
            log_event(_log, "number lookup failed", {"error": type(exc).__name__}, level=logging.WARNING)
    return [{**r, "number": karmic(r.get("dob")) or known.get(norm_email(r.get("email")))} for r in rows]


def get_people_repo() -> PeopleRepo:
    return PeopleRepo()
