"""Data access for retreat enquiries (service-role client)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from app.core.attribution import insert_tolerant
from app.core.supabase_client import get_service_client
from app.modules.admin.repo import _search_term

STATUSES = ("new", "replied", "booked", "closed")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class EnquiriesRepo:
    def __init__(self) -> None:
        self._db = get_service_client()

    def create(self, row: dict) -> dict:
        return insert_tolerant(self._db.table("retreat_enquiries"), row)[0]

    def get(self, enquiry_id: str) -> Optional[dict]:
        rows = self._db.table("retreat_enquiries").select("*").eq("id", enquiry_id).limit(1).execute().data
        return rows[0] if rows else None

    def list(self, status: Optional[str], q: str, limit: int, offset: int) -> tuple[list[dict], int]:
        query = self._db.table("retreat_enquiries").select("*", count="exact")
        if status:
            query = query.eq("status", status)
        term = _search_term(q)
        if term:
            query = query.or_(f"name.ilike.*{term}*,email.ilike.*{term}*,phone.ilike.*{term}*,country.ilike.*{term}*")
        res = query.order("created_at", desc=True).range(offset, offset + limit - 1).execute()
        return res.data, res.count or 0

    def counts(self) -> dict[str, int]:
        out = {}
        for s in STATUSES:
            res = self._db.table("retreat_enquiries").select("id", count="exact").eq("status", s).limit(1).execute()
            out[s] = res.count or 0
        return out

    def update(self, enquiry_id: str, changes: dict) -> Optional[dict]:
        rows = self._db.table("retreat_enquiries").update({**changes, "updated_at": _now()}).eq("id", enquiry_id).execute().data
        return rows[0] if rows else None

    def mark(self, enquiry_id: str, column: str) -> None:
        """Record that the acknowledgement (acknowledged_at) or team notification (notified_at) went out."""
        self._db.table("retreat_enquiries").update({column: _now()}).eq("id", enquiry_id).execute()


def get_enquiries_repo() -> EnquiriesRepo:
    return EnquiriesRepo()
