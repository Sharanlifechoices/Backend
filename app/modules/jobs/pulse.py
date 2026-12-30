"""GREKZ daily pulse: one short, totals-only email a day for the owner's private GREKZ Eye.

The daily job sends it to GREKZ_PULSE_EMAILS, or, when that is empty, to the website owner(s) in the admin
team ("off" switches it off). The owner's GREKZ midnight review reads it
from Gmail (subject starts with PULSE_SUBJECT) and shows the numbers in the Eye. It holds the same kind of
totals as the Insights tab: no names, emails, phone numbers or dates of birth, and no message text.
A copy of the numbers is in a JSON block at the end so the review can read them exactly.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from html import escape

from app.core.config import settings
from app.core.scheduling import today_sgt
from app.modules.insights import ga4

PULSE_SUBJECT = "GREKZ daily pulse"
SGT = timezone(timedelta(hours=8))

_KPIS = (
    ("new_contacts", "New contacts (all forms)"),
    ("signups", "Website sign-ups"),
    ("retreat_enquiries", "Retreat enquiries"),
    ("contact_leads", "Contact Us leads"),
    ("free_reading_leads", "Free reading app leads"),
    ("wiztec_leads", "WizTec leads"),
    ("paid_orders", "Paid orders"),
)


def pulse_recipients(team=None) -> list[str]:
    """GREKZ_PULSE_EMAILS if set ("off" = nobody), otherwise the owners in the admin team. Never plain admins."""
    raw = settings.grekz_pulse_emails.strip()
    if raw.lower() == "off":
        return []
    if raw:
        return [e.strip() for e in raw.split(",") if e.strip()]
    return [m.email for m in team.members() if m.role == "owner" and m.email] if team is not None else []


def _money(rows: list[dict]) -> list[dict]:
    return [{"currency": r["currency"], "amount": round(r["minor"] / 100, 2), "previous": round(r["previous_minor"] / 100, 2)} for r in rows]


def _wa(w: dict) -> dict:
    if not w.get("configured") or w.get("error"):
        return {"connected": False}
    keep = ("messages_in", "messages_in_previous", "messages_out", "people", "customers", "new_contacts", "waiting_over_24h")
    return {"connected": True, **{k: w.get(k) for k in keep}}


def _ga(g: dict) -> dict:
    if not g.get("configured") or g.get("error"):
        return {"connected": False}
    ev = g.get("events") or {}
    return {"connected": True, "visitors": g.get("visitors"), "sessions": g.get("sessions"),
            "free_readings": ev.get("numbersayso_reading", 0), "whatsapp_clicks": ev.get("whatsapp_click", 0),
            "top_sources": [s.get("source") for s in (g.get("sources") or [])[:5]]}


def build_pulse(day: dict, week: dict, ga_day: dict, ga_week: dict, now: datetime) -> dict:
    """`day` and `week` are /admin/insights-style summaries for 1 and 7 days (see insights.router._load)."""
    local = now.astimezone(SGT)
    return {
        "date": today_sgt().isoformat(),
        "made_at_sgt": local.strftime("%Y-%m-%d %H:%M"),
        "last_24h": {**{k: day["kpis"][k]["value"] for k, _ in _KPIS}, "revenue": _money(day["revenue"])},
        "previous_24h": {k: day["kpis"][k]["previous"] for k, _ in _KPIS},
        "last_7_days": {**{k: week["kpis"][k]["value"] for k, _ in _KPIS}, "revenue": _money(week["revenue"])},
        "previous_7_days": {k: week["kpis"][k]["previous"] for k, _ in _KPIS},
        "sales_by_group_7_days": [{"group": g["group"], "currency": g["currency"], "items": g["items"], "amount": round(g["minor"] / 100, 2)}
                                  for g in (week.get("products") or [])[:8]],
        "lead_sources_7_days": (week.get("sources") or [])[:6],
        "languages_7_days": week.get("languages") or {},
        "waiting": {"retreat_enquiries_new": week["enquiries"]["by_status"].get("new", 0),
                    "retreat_enquiries_waiting_24h": week["enquiries"]["waiting_24h"],
                    "contact_leads_new": week["contact_leads"]["by_status"].get("new", 0)},
        "visitors_24h": _ga(ga_day),
        "visitors_7_days": _ga(ga_week),
        "whatsapp_24h": _wa(day.get("whatsapp") or {}),
        "health": [{"label": h["label"], "state": h["state"], "detail": h["detail"]} for h in (week.get("health") or [])
                   if h.get("state") in ("warn", "bad")],
    }


def pulse_email(p: dict) -> tuple[str, str]:
    subject = f"{PULSE_SUBJECT} - {p['date']}"
    d, w, pd, pw = p["last_24h"], p["last_7_days"], p["previous_24h"], p["previous_7_days"]
    rows = "".join(
        f"<tr><td>{escape(label)}</td><td align=right><b>{d[k]}</b> <small>(before {pd[k]})</small></td>"
        f"<td align=right><b>{w[k]}</b> <small>(before {pw[k]})</small></td></tr>" for k, label in _KPIS)

    def money(rows):
        return ", ".join(f"{r['currency']} {r['amount']:,.2f}" for r in rows) or "none"

    v1, v7 = p["visitors_24h"], p["visitors_7_days"]
    vis = (f"<p>Website visitors: <b>{v1.get('visitors')}</b> today and yesterday, <b>{v7.get('visitors')}</b> in 7 days.</p>"
           if v7.get("connected") else "<p>Website visitors: Google Analytics is not connected.</p>")
    wa = p["whatsapp_24h"]
    wap = (f"<p>WhatsApp (24 h): {wa['messages_in']} messages in from {wa['people']} people, {wa['new_contacts']} new; "
           f"{wa['waiting_over_24h']} waiting over a day.</p>" if wa.get("connected") else "<p>WhatsApp: not connected.</p>")
    wt = p["waiting"]
    health = "".join(f"<li>{escape(h['label'])}: {escape(h['detail'])}</li>" for h in p["health"])
    html = (
        f"<div style='font-family:Arial,sans-serif;font-size:14px;color:#222'>"
        f"<h2 style='margin:0 0 6px'>{escape(subject)}</h2>"
        f"<p style='color:#666;margin:0 0 12px'>Totals only, for Sharan's GREKZ Eye. Made {escape(p['made_at_sgt'])} Singapore time.</p>"
        f"<table cellpadding=6 style='border-collapse:collapse'><tr><th align=left></th><th>Last 24 hours</th><th>Last 7 days</th></tr>{rows}"
        f"<tr><td>Sales</td><td align=right><b>{escape(money(d['revenue']))}</b></td><td align=right><b>{escape(money(w['revenue']))}</b></td></tr></table>"
        f"{vis}{wap}"
        f"<p>Waiting for you: {wt['retreat_enquiries_new']} new retreat enquiries ({wt['retreat_enquiries_waiting_24h']} over a day), "
        f"{wt['contact_leads_new']} new Contact Us leads.</p>"
        + (f"<p>Needs a look:</p><ul>{health}</ul>" if health else "")
        + f"<p style='color:#888;font-size:12px'>GREKZ-PULSE-JSON</p><pre style='font-size:11px;color:#555;white-space:pre-wrap'>"
        f"{escape(json.dumps(p, ensure_ascii=False))}</pre></div>"
    )
    return subject, html


async def make_pulse(insights_repo, now: datetime) -> dict:
    from app.modules.insights.router import _load  # same totals as the Insights tab
    from app.modules.insights.service import merge_languages, summarise_health
    from app.modules.insights import mira

    day, week = await asyncio.gather(asyncio.to_thread(_load, insights_repo, 1, now), asyncio.to_thread(_load, insights_repo, 7, now))
    ga_day, ga_week, m = await asyncio.gather(ga4.fetch(1), ga4.fetch(7), mira.fetch(7))
    week["health"] = summarise_health(ga=ga_week, mira=m, whatsapp=week["whatsapp"], **week.pop("_health"))
    day.pop("_health", None)
    week["languages"] = merge_languages(week["languages"], ga_week)
    return build_pulse(day, week, ga_day, ga_week, now)
