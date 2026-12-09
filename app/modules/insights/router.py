"""GET /admin/insights: totals for the admin panel's Insights tab. Admin sign-in required, read-only,
and the response holds no names, emails, phone numbers or dates of birth."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from app.core.admin_auth import require_admin
from app.core.rate_limit import rate_limit
from app.modules.insights import ga4, mira
from app.modules.insights.repo import InsightsRepo, get_insights_repo
from app.modules.insights.service import summarise, summarise_whatsapp
from app.modules.whatsapp import service as wa

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin), Depends(rate_limit("admin", 300, 60))])


def _load(repo: InsightsRepo, days: int, now: datetime) -> dict:
    since2 = now - timedelta(days=days * 2)  # this period and the one before, for the comparison
    data = {
        "profiles": repo.profiles(),
        "enquiries": repo.enquiries(since2),
        "enquiry_status": repo.enquiry_status(),
        "leads": repo.contact_leads(),
        "orders": repo.orders(since2),
        "email_log": repo.email_log(since2),
        "newsletters": repo.newsletters(since2),
    }
    out = summarise(days=days, now=now, **data)
    out["setup"] = {"lead_sources": repo.has_lead_sources, "contact_leads": repo.has_contact_leads}
    out["whatsapp"] = _whatsapp(repo, days, now, since2)
    return out


def _whatsapp(repo: InsightsRepo, days: int, now: datetime, since2: datetime) -> dict:
    if not wa.configured():
        return {"configured": False}
    events = repo.whatsapp_events(since2)
    if events is None:
        return {"configured": True, "error": "WhatsApp tables are missing: run migration 0019 in Supabase."}
    known = {k for k in (wa.contact_key(p) for p in repo.known_phones()) if k}
    return summarise_whatsapp(days=days, now=now, events=events, new_contacts=repo.whatsapp_new_contacts(since2), known=known)


@router.get("/insights")
async def insights(days: int = Query(30), repo: InsightsRepo = Depends(get_insights_repo)):
    if days not in (7, 30, 90, 365):
        raise HTTPException(422, detail="days must be 7, 30, 90 or 365")
    return await build_insights(repo, days, datetime.now(timezone.utc))


async def build_insights(repo: InsightsRepo, days: int, now: datetime) -> dict:
    """The Insights totals; also read by the Grekz Monday report."""
    out, ga, m = await asyncio.gather(run_in_threadpool(_load, repo, days, now), ga4.fetch(days), mira.fetch(days))
    out["ga4"], out["mira"] = ga, m
    if ga.get("visitors") is not None:
        out["funnel"]["visitors"] = ga["visitors"]
    out["setup"].update(ga4=ga.get("configured", False) and "error" not in ga, mira=m.get("configured", False) and "error" not in m,
                        whatsapp=out["whatsapp"].get("configured", False) and "error" not in out["whatsapp"])
    out["generated_at"] = now.isoformat()
    return out
