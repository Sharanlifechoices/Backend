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
from app.modules.insights.service import merge_campaigns, merge_languages, summarise, summarise_health, summarise_whatsapp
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
        "new_leads": repo.new_leads(),
    }
    out = summarise(days=days, now=now, **data)
    out["setup"] = {"lead_sources": repo.has_lead_sources, "contact_leads": repo.has_contact_leads}
    out["whatsapp"], wa_last = _whatsapp(repo, days, now, since2)
    try:
        job_run = repo.last_job_run()
    except Exception:  # never let the health line break the whole tab
        job_run = None
    # Raw rows for the health lines, finished in insights() once Google Analytics and Mira have answered.
    out["_health"] = dict(now=now, profiles=data["profiles"], enquiries=data["enquiry_status"], leads=data["leads"],
                          orders=data["orders"], email_log=data["email_log"], job_run=job_run, whatsapp_last=wa_last,
                          new_leads=data["new_leads"])
    return out


def _whatsapp(repo: InsightsRepo, days: int, now: datetime, since2: datetime) -> tuple[dict, str | None]:
    if not wa.configured():
        return {"configured": False}, None
    events = repo.whatsapp_events(since2)
    if events is None:
        return {"configured": True, "error": "WhatsApp tables are missing: run migration 0019 in Supabase."}, None
    known = {k for k in (wa.contact_key(p) for p in repo.known_phones()) if k}
    last = max((e.get("occurred_at") or "" for e in events), default="") or None
    return summarise_whatsapp(days=days, now=now, events=events, new_contacts=repo.whatsapp_new_contacts(since2), known=known), last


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
    out["campaigns"] = merge_campaigns(out["campaigns"], ga)
    out["languages"] = merge_languages(out["languages"], ga)
    out["wiztec"] = {"leads": out["kpis"]["wiztec_leads"]["value"], "leads_previous": out["kpis"]["wiztec_leads"]["previous"],
                     **({k: ga.get(k) for k in ("wiztec_visits", "wiztec_visitors")} if ga.get("configured") and "error" not in ga else {}),
                     **({"pitch_plays": ga["events"].get("wiztec_pitch_play", 0),
                         "whatsapp_clicks": ga["events"].get("wiztec_whatsapp_click", 0)} if ga.get("events") else {})}
    out["tarot"] = {"leads": out["kpis"]["tarot_leads"]["value"],
                    **({"visits": ga.get("tarot_visits")} if ga.get("configured") and "error" not in ga else {}),
                    **({"readings": ga["events"].get("tarot_reading", 0),
                        "buy_book": ga["events"].get("tarot_buy_book", 0)} if ga.get("events") else {})}
    out["health"] = summarise_health(ga=ga, mira=m, whatsapp=out["whatsapp"], **out.pop("_health"))
    out["generated_at"] = now.isoformat()
    return out
