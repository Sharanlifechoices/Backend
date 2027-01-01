"""Grekz Bots: two small jobs that run inside the daily job.

Grekz Book   - a few days after someone does a free reading in the NumberSaySo app (and ticks the consent box, whose
               wording covers contact "about my reading"), one email about the book for their own karmic number.
               Off until GREKZ_BOOK_EMAILS=true. Skips unsubscribed people and people who already own that book.
               One email per person and number, ever (email_log dedupe).
Grekz Report - on Mondays (Singapore), a short summary for the owners (GREKZ_REPORT_EMAILS): five headline numbers with
               week-on-week arrows and up to three yes/no decisions. Totals only: no names, emails or phone numbers.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import date, datetime, timedelta
from typing import Awaitable, Callable

from app.core.config import settings
from app.core.email_templates import reading_book_email, trend, weekly_report_email
from app.core.languages import stored_lang
from app.core.unsubscribe import unsubscribe_headers, unsubscribe_url
from app.modules.insights.service import karmic

_log = logging.getLogger(__name__)

BOOK_AFTER = timedelta(days=3)
BOOK_CATCHUP = timedelta(days=2)  # a missed cron day is healed by the next runs
SOCIAL_CHANNELS = ("Organic Social", "Paid Social")


async def run_book_emails(repo, log, suppressions, now: datetime, deadline: float, send_once: Callable[..., Awaitable[None]]) -> dict:
    stats = {"sent": 0, "skipped": 0, "failed": 0}
    if not settings.grekz_book_emails:
        stats["off"] = True
        return stats
    leads = await asyncio.to_thread(repo.reading_leads_between, now - BOOK_AFTER - BOOK_CATCHUP, now - BOOK_AFTER)
    emails = [(l.get("email") or "").lower() for l in leads]
    suppressed = await asyncio.to_thread(suppressions.suppressed_among, emails)
    owned = await asyncio.to_thread(repo.owned_book_ids, emails)
    for lead in leads:
        if time.monotonic() > deadline:
            stats["stopped_early"] = True
            return stats
        email = (lead.get("email") or "").lower()
        number = karmic(lead.get("dob"))
        if not email or not number or email in suppressed or (email, f"book-{number}") in owned:
            stats["skipped"] += 1
            continue
        await send_once(log, f"grekz-book:{email}:{number}", "grekz-book", email,
                        lambda n=lead.get("name") or "friend", k=number, e=email, l=stored_lang(lead): reading_book_email(n, k, unsubscribe_url(e, l), l), stats,
                        headers=unsubscribe_headers(email))
    return stats


def _ga_split(ga7: dict, ga14: dict, pick: Callable[[dict], float]) -> tuple[float, float] | None:
    """(this week, week before) for an additive GA figure, from the 7-day and 14-day reports."""
    if not ga7.get("configured") or "error" in ga7 or not ga14.get("configured") or "error" in ga14:
        return None
    this = pick(ga7)
    return this, max(pick(ga14) - this, 0)


def _social(ga: dict) -> float:
    return sum(c["sessions"] for c in ga.get("channels", []) if c.get("channel") in SOCIAL_CHANNELS)


def _readings(ga: dict) -> float:
    return ga.get("events", {}).get("numbersayso_reading", 0)


def _visits(ga14: dict, today: date) -> tuple[float, float] | None:
    if not ga14.get("configured") or "error" in ga14:
        return None
    this = prev = 0
    for d in ga14.get("daily", []):
        age = (today - date.fromisoformat(d["date"])).days
        if 1 <= age <= 7:
            this += d["visitors"]
        elif 8 <= age <= 14:
            prev += d["visitors"]
    return this, prev


def build_report(week: dict, ga14: dict, today: date) -> tuple[list[tuple[str, str, str, str]], list[str]]:
    """Five headline numbers and up to three decisions from the 7-day Insights totals plus a 14-day GA report."""
    ga7 = week.get("ga4") or {}
    kpis = week["kpis"]
    rows: list[tuple[str, str, str, str]] = []

    def ga_row(label: str, pair, note: str):
        if pair is None:
            rows.append((label, "-", "", "Google Analytics is not connected"))
        else:
            rows.append((label, f"{int(pair[0]):,}", trend(*pair), note))

    visits = _visits(ga14, today)
    social = _ga_split(ga7, ga14, _social)
    readings = _ga_split(ga7, ga14, _readings)
    ga_row("Website visits", visits, "Daily visitors added up, Monday to Sunday")
    ga_row("Visits from Facebook and Instagram", social, "Social media visits to the website")
    ga_row("Free readings done", readings, "NumberSaySo app readings, with or without contact details")
    c = kpis["new_contacts"]
    free = kpis["free_reading_leads"]["value"]
    rows.append(("New contacts", f"{c['value']:,}", trend(c["value"], c["previous"]),
                 f"Sign-ups, enquiries and leads; {free} from the free reading app"))
    o = kpis["paid_orders"]
    revenue = ", ".join(f"{r['currency']} {r['minor'] / 100:,.2f}" for r in week.get("revenue", []) if r.get("minor")) or "No sales this week"
    rows.append(("Paid orders", f"{o['value']:,}", trend(o["value"], o["previous"]), revenue))

    decisions: list[str] = []
    if not settings.grekz_book_emails and free:
        people = "1 free reader" if free == 1 else f"{free} free readers"
        decisions.append(f"Switch on Grekz Book? {people} this week would get one email about the book for their own number.")
    waiting = week.get("enquiries", {}).get("waiting_24h", 0)
    if waiting:
        what = "1 retreat enquiry has" if waiting == 1 else f"{waiting} retreat enquiries have"
        decisions.append(f"{what} waited more than a day. Shall Claude draft the replies for you to send?")
    new_leads = week.get("contact_leads", {}).get("by_status", {}).get("new", 0)
    if new_leads:
        what = "1 Contact Us lead is" if new_leads == 1 else f"{new_leads} Contact Us leads are"
        decisions.append(f"{what} still marked new. Shall Claude draft replies for you to send?")
    if readings and readings[0] and not o["value"]:
        decisions.append("People did free readings but nobody bought this week. Post a Book of the week reel that links to the free reading?")
    if social and social[1] and social[0] >= social[1] * 1.2:
        decisions.append("Social visits are up. Re-share this week's best reel to your Story (free)?")
    return rows, decisions[:3]


async def run_weekly_report(insights_repo, log, today: date, deadline: float, send_once: Callable[..., Awaitable[None]],
                            build_insights: Callable[..., Awaitable[dict]], ga_fetch: Callable[[int], Awaitable[dict]], now: datetime) -> dict:
    stats = {"sent": 0, "skipped": 0, "failed": 0}
    recipients = settings.grekz_report_list
    if today.weekday() != 0 or not recipients:
        stats["not_today"] = True
        return stats
    week, ga14 = await asyncio.gather(build_insights(insights_repo, 7, now), ga_fetch(14))
    rows, decisions = build_report(week, ga14, today)
    start, end = today - timedelta(days=7), today - timedelta(days=1)
    label = f"{start.day} {start:%b} - {end.day} {end:%b}"
    admin_url = f"{settings.frontend_url}/secretadmin?tab=insights"
    for to in recipients:
        if time.monotonic() > deadline:
            stats["stopped_early"] = True
            break
        await send_once(log, f"grekz-report:{today.isoformat()}:{to.lower()}", "grekz-report", to,
                        lambda: weekly_report_email(label, rows, decisions, admin_url), stats)
    return stats
