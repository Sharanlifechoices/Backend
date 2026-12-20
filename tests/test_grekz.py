import asyncio
import time
from datetime import date, datetime, timedelta, timezone

import pytest

from app.core.config import settings
from app.core.email_templates import reading_book_email, trend, weekly_report_email
from app.modules.jobs import grekz, service
from tests.test_jobs import FakeLog, FakeSuppressions

NOW = datetime(2026, 12, 14, 1, 0, tzinfo=timezone.utc)  # a Monday
MONDAY = date(2026, 12, 14)


class Repo:
    def __init__(self, leads=(), owned=()):
        self.leads, self.owned = list(leads), set(owned)

    def reading_leads_between(self, since, until):
        return [l for l in self.leads if since <= l["created_at"] <= until]

    def owned_book_ids(self, emails):
        return {o for o in self.owned if o[0] in emails}


def lead(email, days_ago, dob="1990-05-17", name="Asha Rao"):  # 1+9+9+0+0+5+1+7 = 32 -> 5
    return {"id": email, "name": name, "email": email, "dob": dob, "created_at": NOW - timedelta(days=days_ago, minutes=5)}


@pytest.fixture
def sent(monkeypatch):
    out = []

    async def fake_send(**kw):
        out.append(kw)
        return type("R", (), {"provider_id": "mock"})()

    monkeypatch.setattr(service, "send_email", fake_send)
    return out


def books(repo, log=None, supp=None):
    return asyncio.run(grekz.run_book_emails(repo, log or FakeLog(), supp or FakeSuppressions(), NOW, time.monotonic() + 30, service.send_once))


def test_book_emails_are_off_until_switched_on(sent):
    stats = books(Repo([lead("a@x.com", 3)]))
    assert stats["off"] and not sent


def test_book_email_goes_once_about_the_readers_own_number(sent, monkeypatch):
    monkeypatch.setattr(settings, "grekz_book_emails", True)
    repo, log = Repo([lead("A@x.com", 3), lead("old@x.com", 9), lead("new@x.com", 1)]), FakeLog()
    books(repo, log)
    books(repo, log)  # a rerun never sends twice
    assert [s["to"] for s in sent] == ["a@x.com"]
    assert "number 5" in sent[0]["subject"] and "/books/5?" in sent[0]["html"] and "Unsubscribe" in sent[0]["html"]


def test_book_email_skips_owners_unsubscribed_and_missing_dob(sent, monkeypatch):
    monkeypatch.setattr(settings, "grekz_book_emails", True)
    supp = FakeSuppressions()
    supp.emails.add("unsub@x.com")
    repo = Repo([lead("owner@x.com", 3), lead("unsub@x.com", 3), lead("nodob@x.com", 3, dob=None), lead("other@x.com", 3)],
                owned={("owner@x.com", "book-5"), ("other@x.com", "book-2")})
    stats = books(repo, supp=supp)
    assert [s["to"] for s in sent] == ["other@x.com"] and stats["skipped"] == 3


def week(**over):
    base = {
        "ga4": {"configured": True, "channels": [{"channel": "Organic Social", "sessions": 30}, {"channel": "Direct", "sessions": 50}],
                "events": {"numbersayso_reading": 12}},
        "kpis": {"new_contacts": {"value": 8, "previous": 4}, "free_reading_leads": {"value": 3, "previous": 1},
                 "paid_orders": {"value": 0, "previous": 2}},
        "revenue": [{"currency": "SGD", "minor": 0}],
        "enquiries": {"waiting_24h": 1}, "contact_leads": {"by_status": {"new": 2}},
    }
    base.update(over)
    return base


GA14 = {"configured": True, "channels": [{"channel": "Organic Social", "sessions": 50}], "events": {"numbersayso_reading": 20},
        "daily": [{"date": (MONDAY - timedelta(days=d)).isoformat(), "visitors": 10 if d <= 7 else 5} for d in range(0, 15)]}


def test_report_has_five_headlines_with_arrows_and_at_most_three_decisions():
    rows, decisions = grekz.build_report(week(), GA14, MONDAY)
    assert [r[0] for r in rows] == ["Website visits", "Visits from Facebook and Instagram", "Free readings done", "New contacts", "Paid orders"]
    assert rows[0][1:3] == ("70", "▲ 100%")      # 7 days x 10 vs 7 days x 5
    assert rows[1][1:3] == ("30", "▲ 50%")       # 30 this week vs 50 - 30 = 20 before
    assert rows[4][2] == "▼ 100%"
    assert len(decisions) == 3 and decisions[0].startswith("Switch on Grekz Book")


def test_report_without_google_analytics_still_works():
    rows, _ = grekz.build_report(week(ga4={"configured": False}), {"configured": False}, MONDAY)
    assert rows[0][1] == "-" and rows[3][1] == "8"


def test_report_goes_on_mondays_only_once_per_recipient(sent, monkeypatch):
    monkeypatch.setattr(settings, "grekz_report_emails", "owner@x.com, partner@x.com")
    log = FakeLog()

    async def fake_build(repo, days, now):
        return week()

    async def fake_ga(days):
        return GA14

    def go(day):
        return asyncio.run(grekz.run_weekly_report(object(), log, day, time.monotonic() + 30, service.send_once, fake_build, fake_ga, NOW))

    assert go(MONDAY + timedelta(days=1))["not_today"]
    go(MONDAY)
    go(MONDAY)
    assert sorted(s["to"] for s in sent) == ["owner@x.com", "partner@x.com"]
    assert "Your decisions this week" in sent[0]["html"]


def test_templates_escape_and_trend_words():
    assert trend(5, 5) == "= same" and trend(3, 0) == "▲ new" and trend(9, 12) == "▼ 25%"
    _, html = reading_book_email("<b>Asha</b>", 3, "https://x/u")
    assert "&lt;b&gt;Asha" in html and "Realistic Taskmaster" in html
    _, html = weekly_report_email("7 Dec - 13 Dec", [("<x>", "1", "▲ new", "")], [], "https://x/a")
    assert "&lt;x&gt;" in html and "No decisions needed" in html
