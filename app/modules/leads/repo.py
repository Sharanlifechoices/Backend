"""Data access for Contact Us leads (service-role client)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from app.core.attribution import insert_tolerant
from app.core.supabase_client import get_service_client
from app.modules.admin.repo import _search_term

STATUSES = ("new", "replied", "customer", "closed")


class LeadsRepo:
    def __init__(self) -> None:
        self._db = get_service_client()

    def create(self, row: dict) -> dict:
        return insert_tolerant(self._db.table("contact_leads"), row)[0]

    def list(self, status: Optional[str], q: str, limit: int, offset: int) -> tuple[list[dict], int]:
        query = self._db.table("contact_leads").select("*", count="exact")
        if status:
            query = query.eq("status", status)
        term = _search_term(q)
        if term:
            query = query.or_(f"name.ilike.*{term}*,email.ilike.*{term}*,phone.ilike.*{term}*")
        res = query.order("created_at", desc=True).range(offset, offset + limit - 1).execute()
        return res.data, res.count or 0

    def counts(self) -> dict[str, int]:
        out = {}
        for s in STATUSES:
            res = self._db.table("contact_leads").select("id", count="exact").eq("status", s).limit(1).execute()
            out[s] = res.count or 0
        return out

    def update(self, lead_id: str, changes: dict) -> Optional[dict]:
        now = datetime.now(timezone.utc).isoformat()
        rows = self._db.table("contact_leads").update({**changes, "updated_at": now}).eq("id", lead_id).execute().data
        return rows[0] if rows else None


def get_leads_repo() -> LeadsRepo:
    return LeadsRepo()
