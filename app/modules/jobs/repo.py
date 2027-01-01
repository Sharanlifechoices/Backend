"""Data access for the daily jobs and the email dedupe log (service-role client)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import uuid4

from postgrest.exceptions import APIError

from app.core.supabase_client import get_service_client

_UNIQUE_VIOLATION = "23505"
_STALE_PENDING = timedelta(hours=1)  # a claim older than this is a crashed attempt; allow a retry


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


class EmailLogRepo:
    def __init__(self) -> None:
        self._db = get_service_client()

    def claim(self, key: str, kind: str, recipient: str) -> bool:
        """True if the caller may send this email now. False if it was already sent or is in flight.
        Failed (and long-stale pending) attempts can be claimed again."""
        try:
            self._db.table("email_log").insert({"dedupe_key": key, "kind": kind, "recipient": recipient}).execute()
            return True
        except APIError as exc:
            if getattr(exc, "code", "") != _UNIQUE_VIOLATION:
                raise
        now = datetime.now(timezone.utc)
        stale = _iso(now - _STALE_PENDING)
        rows = (
            self._db.table("email_log")
            .update({"status": "pending", "error": None, "updated_at": _iso(now)})
            .eq("dedupe_key", key)
            .or_(f"status.eq.failed,and(status.eq.pending,updated_at.lt.{stale})")
            .execute().data
        )
        return bool(rows)

    def mark_sent(self, key: str, provider_id: str) -> None:
        self._db.table("email_log").update(
            {"status": "sent", "provider_id": provider_id, "updated_at": _iso(datetime.now(timezone.utc))}
        ).eq("dedupe_key", key).execute()

    def record(self, kind: str, recipient: str, status: str, provider_id: str = "", error: str = "") -> None:
        """One line per email sent outside the daily jobs (welcome, order, retreat, sign-in codes...)."""
        now = _iso(datetime.now(timezone.utc))
        self._db.table("email_log").insert({
            "dedupe_key": f"log:{kind}:{uuid4().hex}", "kind": kind, "recipient": recipient, "status": status,
            "provider_id": provider_id or None, "error": (error or None) and error[:500], "created_at": now, "updated_at": now,
        }).execute()

    def mark_failed(self, key: str, error: str) -> None:
        self._db.table("email_log").update(
            {"status": "failed", "error": error[:500], "updated_at": _iso(datetime.now(timezone.utc))}
        ).eq("dedupe_key", key).execute()


class JobsRepo:
    def __init__(self) -> None:
        self._db = get_service_client()

    def paid_orders_between(self, since: datetime, until: datetime) -> list[dict]:
        return (
            self._db.table("orders").select("id, user_id, email, customer_name, paid_at, attribution, order_items(title)")
            .eq("status", "paid").gte("paid_at", _iso(since)).lte("paid_at", _iso(until)).execute().data
        )

    def birthday_profiles(self, month: int, day: int) -> list[dict]:
        return self._db.rpc("birthday_profiles", {"m": month, "d": day}).execute().data

    def birthday_guest_buyers(self, month: int, day: int) -> list[dict]:
        """Buyers without an account whose birthday is on file (imported from the old site)."""
        return self._db.rpc("birthday_guest_buyers", {"m": month, "d": day}).execute().data

    def stale_unverified(self, cutoff: datetime) -> list[dict]:
        return (
            self._db.table("profiles").select("user_id, email").eq("email_verified", False)
            .lt("created_at", _iso(cutoff)).execute().data
        )

    def reading_leads_between(self, since: datetime, until: datetime) -> list[dict]:
        """Free-reading-app leads (contact consent ticked) with a date of birth, for the Grekz Book email."""
        return (
            self._db.table("contact_leads").select("id, name, email, dob, created_at, attribution")
            .eq("form", "numbersayso_app").eq("contact_consent", True).not_.is_("dob", "null")
            .gte("created_at", _iso(since)).lte("created_at", _iso(until)).execute().data
        )

    def owned_book_ids(self, emails: list[str]) -> set[tuple[str, str]]:
        """(email, item_id) for every book these people have already paid for."""
        wanted = sorted({e for e in emails if e})
        if not wanted:
            return set()
        rows = (
            self._db.table("orders").select("email, order_items(item_id)")
            .eq("status", "paid").in_("email", wanted).execute().data
        )
        return {((r.get("email") or "").lower(), i.get("item_id") or "") for r in rows for i in r.get("order_items") or []}

    def delete_user(self, user_id: str) -> None:
        self._db.auth.admin.delete_user(user_id)

    def delete_old_mira_messages(self, cutoff: datetime) -> None:
        """Mira's WhatsApp chat memory is kept for 30 days only (migration 0020)."""
        self._db.table("mira_messages").delete().lt("created_at", _iso(cutoff)).execute()


_jobs: Optional[JobsRepo] = None
_log: Optional[EmailLogRepo] = None


def get_jobs_repo() -> JobsRepo:
    global _jobs
    if _jobs is None:
        _jobs = JobsRepo()
    return _jobs


def get_email_log() -> EmailLogRepo:
    global _log
    if _log is None:
        _log = EmailLogRepo()
    return _log
