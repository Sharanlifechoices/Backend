"""Insights tab, Contact Us leads, lead sources, email log and receipts."""

import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core import email as email_mod
from app.core import rate_limit
from app.core.attribution import Attribution, attribution_fields, channel_for
from app.core.config import settings
from app.core.email_templates import purchase_email
from app.main import app
from app.modules.insights import ga4, mira
from app.modules.insights.repo import get_insights_repo
from app.modules.insights.service import karmic, language_totals, merge_campaigns, merge_languages, summarise, summarise_health
from app.modules.leads.repo import get_leads_repo
from app.modules.orders.service import build_receipt, receipt_number

SECRET = "admin-secret-for-tests"
H = {"X-Admin-Secret": SECRET}
NOW = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)


def ago(days=0, hours=0):
    return (NOW - timedelta(days=days, hours=hours)).isoformat()


# ---- attribution -------------------------------------------------------------------------
@pytest.mark.parametrize("data,expected", [
    ({"source": "instagram", "medium": "social"}, "instagram"),
    ({"source": "ig"}, "instagram"),
    ({"source": "fb", "campaign": "numbersayso"}, "facebook"),
    ({"medium": "email", "source": "newsletter"}, "email"),
    ({"referrer": "https://l.instagram.com/x?y=1"}, "instagram"),
    ({"referrer": "www.google.com"}, "google"),
    ({"referrer": "chatgpt.com"}, "ai"),
    ({"referrer": "www.my-lifechoices.com"}, "website"),
    ({"landing": "/retreats"}, "direct"),
    ({"source": "partnersite"}, "other"),
])
def test_channel_labels(data, expected):
    assert channel_for(Attribution(**data)) == expected


def test_attribution_keeps_no_query_strings_or_paths_from_other_sites():
    a = Attribution(referrer="https://mail.example.com/inbox?u=asha@example.com", landing="/books?email=asha@example.com#x", bogus="x")
    fields = attribution_fields(a)
    assert "asha" not in json.dumps(fields)
    assert fields["attribution"] == {"referrer": "mail.example.com", "landing": "/books"}
    assert attribution_fields(None) == {} and attribution_fields(Attribution()) == {}


# ---- aggregation -------------------------------------------------------------------------
def rows():
    profiles = [
        {"user_id": "u1", "full_name": "A", "phone": "+65 1", "dob": "1990-05-14", "email_verified": True, "is_unsubscribed": False, "created_at": ago(2), "channel": "instagram"},
        {"user_id": "u2", "full_name": "B", "phone": "", "dob": "1985-12-05", "email_verified": False, "is_unsubscribed": True, "created_at": ago(10), "channel": ""},
        {"user_id": "u3", "full_name": "C", "phone": "", "dob": None, "email_verified": True, "is_unsubscribed": False, "created_at": ago(45)},
    ]
    enquiries = [{"id": "e1", "created_at": ago(1, 1), "status": "new", "source": "website", "channel": "google"},
                 {"id": "e2", "created_at": ago(3), "status": "replied", "source": "whatsapp", "channel": ""}]
    status = enquiries + [{"status": "new", "created_at": ago(0, 2)}]
    leads = [{"id": "l1", "created_at": ago(4), "status": "new", "dob": "2000-01-01", "channel": "facebook", "form": "numbersayso_app"}]
    orders = [
        {"id": "o1", "email": "x", "status": "paid", "total_minor": 2775, "currency": "SGD", "created_at": ago(5), "paid_at": ago(5), "channel": "instagram",
         "order_items": [{"item_id": "book-3", "type": "book", "price_minor": 2775}]},
        {"id": "o2", "email": "y", "status": "created", "total_minor": 9600, "currency": "SGD", "created_at": ago(6), "paid_at": None,
         "order_items": [{"item_id": "svc", "type": "service", "price_minor": 9600}]},
        {"id": "o3", "email": "z", "status": "paid", "total_minor": 1575, "currency": "SGD", "created_at": ago(40), "paid_at": ago(40),
         "order_items": [{"item_id": "book-love", "type": "book", "price_minor": 1575}]},
    ]
    log = [{"kind": "welcome", "status": "sent", "created_at": ago(2)}, {"kind": "purchase", "status": "failed", "created_at": ago(5)},
           {"kind": "birthday", "status": "sent", "created_at": ago(50)}]
    return dict(profiles=profiles, enquiries=enquiries, enquiry_status=status, leads=leads, orders=orders, email_log=log, newsletters=[])


def test_summary_counts_this_period_and_the_one_before():
    out = summarise(days=30, now=NOW, **rows())
    k = out["kpis"]
    assert k["signups"] == {"value": 2, "previous": 1, "change_pct": 100.0}
    assert k["retreat_enquiries"]["value"] == 2 and k["contact_leads"]["value"] == 1
    assert k["free_reading_leads"]["value"] == 1 and k["free_reading_leads"]["previous"] == 0
    assert k["new_contacts"]["value"] == 5 and k["paid_orders"] == {"value": 1, "previous": 1, "change_pct": 0.0}
    assert out["revenue"] == [{"currency": "SGD", "minor": 2775, "previous_minor": 1575}]
    assert out["period"]["bucket"] == "day" and sum(b["signups"] for b in out["contacts_series"]) == 2
    assert {s["channel"]: s["count"] for s in out["sources"]} == {"instagram": 1, "unknown": 1, "google": 1, "whatsapp": 1, "facebook": 1}
    assert out["funnel"] == {"visitors": None, "contacts": 5, "verified": 1, "checkout_started": 2, "paid": 1}
    assert out["completeness"] == {"total": 3, "name": 3, "email": 3, "verified": 2, "dob": 2, "phone": 1, "subscribed": 2}
    assert out["products"] == [{"group": "Numbers Say So books", "currency": "SGD", "items": 1, "minor": 2775}]
    assert out["birthdays"]["with_dob"] == 3 and out["birthdays"]["next_7_days"] == 1  # 5 Dec is within 7 days of 3 Dec
    assert out["emails"][0]["kind"] == "welcome" and out["emails"][1] == {"kind": "purchase", "label": "Order confirmation and receipt", "sent": 0, "failed": 1, "pending": 0}
    assert out["enquiries"] == {"by_status": {"new": 2, "replied": 1, "booked": 0, "closed": 0}, "waiting_24h": 1}


def test_karmic_matches_the_website():
    assert karmic("1990-05-14") == 2 and karmic("2000-01-01") == 4 and karmic(None) is None


def test_year_view_uses_monthly_buckets():
    out = summarise(days=365, now=NOW, **rows())
    assert out["period"]["bucket"] == "month" and len(out["contacts_series"]) == 13


# ---- endpoint ------------------------------------------------------------------------------
class FakeInsightsRepo:
    has_lead_sources = True
    has_contact_leads = True

    def __init__(self):
        r = rows()
        for p in r["profiles"]:
            p["email"] = "secret-person@example.com"
        self.r = r

    def profiles(self): return self.r["profiles"]
    def enquiries(self, since): return self.r["enquiries"]
    def enquiry_status(self): return self.r["enquiry_status"]
    def contact_leads(self, since=None): return self.r["leads"]
    def new_leads(self): return [l for l in self.r["leads"] if l["status"] == "new"]
    def orders(self, since): return self.r["orders"]
    def email_log(self, since): return self.r["email_log"]
    def newsletters(self, since): return []
    def whatsapp_events(self, since): return []
    def whatsapp_new_contacts(self, since): return []
    def known_phones(self): return ["+65 1111 2222"]
    def last_job_run(self): return {"status": "sent", "created_at": datetime.now(timezone.utc).isoformat()}


@pytest.fixture
def admin(monkeypatch):
    rate_limit.reset_all()
    monkeypatch.setattr(settings, "admin_secret", SECRET)
    app.dependency_overrides[get_insights_repo] = FakeInsightsRepo
    yield TestClient(app)
    app.dependency_overrides.pop(get_insights_repo, None)


def test_insights_need_admin_sign_in(admin):
    assert admin.get("/admin/insights").status_code in (401, 403)


def test_insights_return_totals_and_no_personal_details(admin, monkeypatch):
    monkeypatch.setattr(settings, "ga4_property_id", "")
    monkeypatch.setattr(settings, "elevenlabs_api_key", "")
    monkeypatch.setattr(settings, "telnyx_public_key", "")
    r = admin.get("/admin/insights?days=90", headers=H)
    assert r.status_code == 200
    body = r.json()
    assert body["ga4"] == {"configured": False} and body["mira"] == {"configured": False} and body["whatsapp"] == {"configured": False}
    assert body["setup"] == {"lead_sources": True, "contact_leads": True, "ga4": False, "mira": False, "whatsapp": False}
    for secret in ("secret-person", "1990-05-14", "+65 1"):
        assert secret not in r.text
    assert admin.get("/admin/insights?days=12", headers=H).status_code == 422


def test_ga4_visitors_fill_the_top_of_the_funnel(admin, monkeypatch):
    async def fake_ga(days):
        return {"configured": True, "visitors": 4820, "events": {"whatsapp_click": 7}}

    async def fake_mira(days):
        return {"configured": True, "error": "ElevenLabs did not answer. Check the API key."}

    monkeypatch.setattr(ga4, "fetch", fake_ga)
    monkeypatch.setattr(mira, "fetch", fake_mira)
    body = admin.get("/admin/insights?days=30", headers=H).json()
    assert body["funnel"]["visitors"] == 4820 and body["setup"]["ga4"] is True and body["setup"]["mira"] is False


def test_mira_summary():
    out = mira.summarise([
        {"start_time_unix_secs": 1764748800, "call_duration_secs": 90, "call_successful": "success", "main_language": "en", "conversation_initiation_source": "widget"},
        {"start_time_unix_secs": 1764748900, "call_duration_secs": 30, "call_successful": "failure"},
    ])
    assert out["conversations"] == 2 and out["minutes"] == 2.0 and out["outcomes"] == {"success": 1, "failure": 1}
    assert out["languages"] == {"en": 1, "unknown": 1} and out["by_day"] == [{"date": "2025-12-03", "count": 2}]


# ---- Contact Us leads ------------------------------------------------------------------------
class FakeLeadsRepo:
    def __init__(self):
        self.rows = []

    def create(self, row):
        row = {**row, "id": f"lead-{len(self.rows) + 1}", "status": "new"}
        self.rows.append(row)
        return row

    def list(self, status, q, limit, offset):
        rows = [r for r in self.rows if not status or r["status"] == status]
        return rows, len(rows)

    def counts(self):
        return {s: sum(r["status"] == s for r in self.rows) for s in ("new", "replied", "customer", "closed")}

    def update(self, lead_id, changes):
        row = next((r for r in self.rows if r["id"] == lead_id), None)
        if row:
            row.update(changes)
        return row


@pytest.fixture
def leads(monkeypatch):
    rate_limit.reset_all()
    monkeypatch.setattr(settings, "admin_secret", SECRET)
    repo = FakeLeadsRepo()
    app.dependency_overrides[get_leads_repo] = lambda: repo
    client = TestClient(app)
    client.repo = repo
    yield client
    app.dependency_overrides.pop(get_leads_repo, None)


LEAD = {"name": " Asha ", "email": "Asha@Example.com", "dob": "1990-05-14", "contact_consent": True,
        "attribution": {"source": "instagram", "landing": "/books?x=1"}}


def test_contact_lead_is_saved_with_consent_and_channel(leads):
    r = leads.post("/contact-leads", json=LEAD)
    assert r.status_code == 201
    row = leads.repo.rows[0]
    assert row["name"] == "Asha" and row["email"] == "asha@example.com" and row["dob"] == "1990-05-14"
    assert row["channel"] == "instagram" and row["attribution"] == {"source": "instagram", "landing": "/books"}
    assert row["marketing_consent"] is False and "contact me" in row["consent_text"] and "news" not in row["consent_text"]


def test_contact_lead_needs_the_tick_box_and_ignores_bots(leads):
    assert leads.post("/contact-leads", json={**LEAD, "contact_consent": False}).status_code == 422
    assert leads.post("/contact-leads", json={**LEAD, "company": "spam"}).status_code == 201
    assert leads.repo.rows == []
    assert leads.post("/contact-leads", json={**LEAD, "dob": "2999-01-01"}).status_code == 422
    assert leads.post("/contact-leads", json={**LEAD, "dob": ""}).status_code == 201


def test_numbersayso_app_lead_keeps_its_own_consent_and_a_readable_note(leads):
    app_lead = {**LEAD, "phone": "+65 9123 4567", "form": "numbersayso_app", "marketing_consent": True,
                "details": {"action": "deep_reading", "mode": "deep", "number": 7, "country": "Singapore",
                            "birth_time": "06:30", "birth_place": " Ipoh,  Malaysia ", "preferred_slot": "2026-12-10 2:00 pm (Singapore time)"}}
    assert leads.post("/contact-leads", json=app_lead).status_code == 201
    row = leads.repo.rows[0]
    assert row["form"] == "numbersayso_app" and row["phone"] == "+65 9123 4567"
    assert row["consent_text"].startswith("I agree to share these details with SharanJi Baba") and "news" in row["consent_text"]
    assert row["admin_notes"] == ("From the NumberSaySo app: 5-minute deeper reading, number 7, asked for a deeper reading, "
                                  "preferred slot 2026-12-10 2:00 pm (Singapore time), country Singapore, born at 06:30, in Ipoh, Malaysia.")
    # Contact Us leads are unchanged: their own form and wording, no note.
    assert leads.post("/contact-leads", json={**LEAD, "email": "b@example.com"}).status_code == 201
    other = leads.repo.rows[1]
    assert other["form"] == "contact_us" and "admin_notes" not in other and "about my message" in other["consent_text"]
    # Unknown forms and silly numbers are refused.
    assert leads.post("/contact-leads", json={**LEAD, "form": "other"}).status_code == 422
    assert leads.post("/contact-leads", json={**app_lead, "details": {"number": 12}}).status_code == 422


def test_admin_lists_and_updates_contact_leads(leads):
    leads.post("/contact-leads", json=LEAD)
    assert leads.get("/admin/contact-leads").status_code in (401, 403)
    body = leads.get("/admin/contact-leads", headers=H).json()
    assert body["total"] == 1 and body["counts"]["new"] == 1
    r = leads.patch("/admin/contact-leads/lead-1", json={"status": "replied", "admin_notes": " sent prices "}, headers=H)
    assert r.json()["status"] == "replied" and r.json()["admin_notes"] == "sent prices"
    assert leads.patch("/admin/contact-leads/nope", json={"status": "closed"}, headers=H).status_code == 404


# ---- email log ----------------------------------------------------------------------------------
def test_every_email_is_recorded_unless_the_caller_keeps_its_own_log(monkeypatch):
    seen = []
    monkeypatch.setattr(settings, "email_mode", "mock")
    email_mod.set_recorder(lambda *a: seen.append(a))
    try:
        import asyncio
        asyncio.run(email_mod.send_email(to="a@b.c", subject="s", html="<p>x</p>", kind="welcome"))
        asyncio.run(email_mod.send_email(to="a@b.c", subject="s", html="<p>x</p>", kind="birthday", record=False))
        email_mod.set_recorder(lambda *a: (_ for _ in ()).throw(RuntimeError("db down")))
        asyncio.run(email_mod.send_email(to="a@b.c", subject="s", html="<p>x</p>", kind="welcome"))  # never raises
    finally:
        email_mod.set_recorder(None)
    assert seen == [("welcome", "a@b.c", "sent", "mock-welcome", "")]


# ---- receipts -----------------------------------------------------------------------------------
def test_order_email_carries_a_receipt():
    order = {"id": "1a2b3c4d-0000-0000-0000-000000000000", "total_minor": 12375, "currency": "SGD",
             "paid_at": "2026-12-02T18:30:00+00:00", "razorpay_payment_id": "pay_ABC123"}
    items = [{"title": "The Numbers Say So", "price_minor": 2775, "currency": "SGD"}, {"title": "Numerology Session", "price_minor": 9600, "currency": "SGD"}]
    receipt = build_receipt(order, items)
    assert receipt["number"] == receipt_number(order["id"]) == "ML-1A2B3C4D"
    assert receipt["date"] == "03 Dec 2026"  # Singapore time
    _, html = purchase_email("Asha", [{"type": "service", "title": "Numerology Session"}], "SGD 123.75", receipt)
    for text in ("Your receipt", "ML-1A2B3C4D", "03 Dec 2026", "pay_ABC123", "SGD 27.75", "SGD 96.00", "SGD 123.75"):
        assert text in html


# ---- Stage 1 (Dec 2026): WizTec leads, campaigns, health -------------------------------------------
def test_wiztec_lead_keeps_its_own_consent_and_a_note(leads):
    body = {"name": "Lim", "email": "lim@pub.example", "phone": "+66 81 234 5678", "contact_consent": True, "form": "wiztec",
            "wiztec": {"business": " Songkhla  Pub ", "need": "Bookings and a menu app"}, "attribution": {"source": "fb", "campaign": "wiztec"}}
    assert leads.post("/contact-leads", json=body).status_code == 201
    row = leads.repo.rows[0]
    assert row["form"] == "wiztec" and row["consent_text"].startswith("I agree that WizTec and My LifeChoices")
    assert row["admin_notes"] == "From the WizTec page. business: Songkhla Pub. needs: Bookings and a menu app."
    assert row["attribution"]["campaign"] == "wiztec" and "dob" in row and row["dob"] is None


def test_tarot_game_lead_keeps_its_own_consent_and_a_note(leads):
    body = {"name": "Maria", "email": "maria@example.com", "dob": "1966-10-20", "contact_consent": True, "form": "tarot_app",
            "tarot": {"number": 7, "birth_card": 7, "question": "  What about my   new business? "}}
    assert leads.post("/contact-leads", json=body).status_code == 201
    row = leads.repo.rows[0]
    assert row["form"] == "tarot_app" and row["consent_text"].endswith("about my tarot reading.")
    assert row["admin_notes"] == ("From the Tarot with Baba Ji game: downloaded the reading PDF, number 7, birth card 7, "
                                  "question: What about my new business?.")
    bad = {**body, "tarot": {"number": 12}}
    assert leads.post("/contact-leads", json=bad).status_code == 422


def test_twin_answer_and_birth_time_go_into_the_lead_note(leads):
    body = {"name": "Maria", "email": "maria@example.com", "dob": "1966-10-20", "contact_consent": True, "form": "tarot_app",
            "tarot": {"number": 7, "birth_card": 7, "birth_time": "07:45", "twin": True}}
    assert leads.post("/contact-leads", json=body).status_code == 201
    assert leads.repo.rows[0]["admin_notes"] == ("From the Tarot with Baba Ji game: downloaded the reading PDF, number 7, "
                                                 "birth card 7, born at 07:45, twin: yes.")
    assert leads.post("/contact-leads", json={**body, "tarot": {"birth_time": "25:99"}}).status_code == 422
    app = {"name": "Li", "email": "li@example.com", "dob": "1990-01-02", "contact_consent": True, "form": "numbersayso_app",
           "details": {"number": 3, "birth_time": "06:10", "twin": False}}
    assert leads.post("/contact-leads", json=app).status_code == 201
    assert leads.repo.rows[-1]["admin_notes"].endswith("born at 06:10, twin: no.")


def test_soulmate_sketch_lead_keeps_its_own_consent_and_numbers(leads):
    body = {"name": "Maya", "email": "maya@example.com", "dob": "1985-02-14", "contact_consent": True, "form": "soulmate_sketch",
            "sketch": {"number": 3, "soulmate_number": 3, "drawn_to": "man"}}
    assert leads.post("/contact-leads", json=body).status_code == 201
    row = leads.repo.rows[0]
    assert row["form"] == "soulmate_sketch" and "about my soulmate sketch" in row["consent_text"]
    assert row["admin_notes"] == "From the Soulmate Sketch page, their number 3, soulmate number 3, drawn to a man."
    bad = {**body, "sketch": {"number": 12}}
    assert leads.post("/contact-leads", json=bad).status_code == 422


def test_wiztec_leads_and_campaigns_are_counted():
    r = rows()
    r["leads"] = r["leads"] + [{"id": "l2", "created_at": ago(1), "status": "new", "form": "wiztec", "campaign": "wiztec"},
                               {"id": "l3", "created_at": ago(1), "status": "new", "form": "tarot_app", "campaign": None}]
    r["profiles"][0]["campaign"] = "NumberSaySo"
    r["orders"][0]["campaign"] = "numbersayso"
    r["email_log"] = r["email_log"] + [{"kind": "job-daily", "status": "sent", "created_at": ago(1)}]
    out = summarise(days=30, now=NOW, **r)
    assert out["kpis"]["wiztec_leads"] == {"value": 1, "previous": 0, "change_pct": None}
    assert out["kpis"]["tarot_leads"] == {"value": 1, "previous": 0, "change_pct": None}
    assert out["campaigns"]["numbersayso"] == {"campaign": "numbersayso", "contacts": 1, "orders": 1, "sales": {"SGD": 2775}}
    assert out["campaigns"]["wiztec"]["contacts"] == 1
    assert all(e["kind"] != "job-daily" for e in out["emails"])  # the job marker is not an email
    merged = merge_campaigns(out["campaigns"], {"configured": True, "campaigns": [
        {"campaign": "numbersayso", "sessions": 40, "shop_views": 12}, {"campaign": "(direct)", "sessions": 99}, {"campaign": "yoga", "sessions": 5}]})
    assert [m["campaign"] for m in merged] == ["numbersayso", "wiztec", "yoga"]
    assert merged[0]["visits"] == 40 and merged[0]["shop_views"] == 12 and merged[1]["visits"] == 0
    assert merge_campaigns(out["campaigns"], {"configured": False})[0]["visits"] is None


def test_health_lines():
    base = dict(now=NOW, profiles=[{"created_at": ago(2)}], enquiries=[], leads=[], orders=[{"status": "paid", "paid_at": ago(3)}],
                email_log=[{"kind": "welcome", "status": "sent", "created_at": ago(1)}],
                job_run={"status": "sent", "created_at": ago(0, 5)}, ga={"configured": True, "visitors": 10},
                mira={"configured": False}, whatsapp={"configured": True}, whatsapp_last=None)
    h = {x["key"]: x for x in summarise_health(**base)}
    assert {k: v["state"] for k, v in h.items()} == {"daily_job": "ok", "emails": "ok", "replies": "ok", "forms": "ok", "payments": "ok",
                                                     "ga4": "ok", "mira": "off", "whatsapp": "warn"}
    h = {x["key"]: x for x in summarise_health(**{**base, "job_run": {"status": "sent", "created_at": ago(2)},
                                                   "email_log": [{"kind": "purchase", "status": "failed", "created_at": ago(1)}] * 3,
                                                   "profiles": [{"created_at": ago(9)}], "ga": {"configured": True, "error": "GA down"}})}
    assert h["daily_job"]["state"] == "bad" and h["emails"]["state"] == "bad" and h["forms"]["state"] == "warn"
    assert h["ga4"] == {"key": "ga4", "label": "Google Analytics", "state": "bad", "detail": "GA down", "last": None}
    assert summarise_health(**{**base, "job_run": None})[0]["state"] == "warn"


def test_insights_endpoint_has_campaigns_wiztec_and_health(admin, monkeypatch):
    async def fake_ga(days):
        return {"configured": True, "visitors": 50, "wiztec_visits": 9, "wiztec_visitors": 6,
                "tarot_visits": 12,
                "events": {"wiztec_pitch_play": 3, "wiztec_whatsapp_click": 2, "tarot_reading": 5, "tarot_buy_book": 1}, "campaigns": [{"campaign": "numbersayso", "sessions": 20, "shop_views": 4}]}

    async def fake_mira(days):
        return {"configured": False}

    monkeypatch.setattr(ga4, "fetch", fake_ga)
    monkeypatch.setattr(mira, "fetch", fake_mira)
    monkeypatch.setattr(settings, "telnyx_public_key", "")
    body = admin.get("/admin/insights?days=30", headers=H).json()
    assert body["wiztec"] == {"leads": 0, "leads_previous": 0, "wiztec_visits": 9, "wiztec_visitors": 6, "pitch_plays": 3, "whatsapp_clicks": 2}
    assert body["tarot"] == {"leads": 0, "visits": 12, "readings": 5, "buy_book": 1}
    assert body["campaigns"][0]["campaign"] == "numbersayso" and body["campaigns"][0]["visits"] == 20
    assert {x["key"] for x in body["health"]} >= {"daily_job", "emails", "ga4", "mira", "whatsapp"}
    assert "_health" not in body


def test_ga4_campaign_rows_join_shop_views():
    rows_ = ga4.campaign_rows([{"d": ["numbersayso"], "m": ["30"]}], [{"d": ["numbersayso", "/shop"], "m": ["5"]},
                                                                      {"d": ["numbersayso", "/zh/books/3"], "m": ["2"]}, {"d": ["yoga", "/shop"], "m": ["1"]}])
    assert rows_ == [{"campaign": "numbersayso", "sessions": 30, "shop_views": 7}, {"campaign": "yoga", "sessions": 0, "shop_views": 1}]


# ---- languages -----------------------------------------------------------------------------
@pytest.mark.parametrize("path,lang", [
    ("/", "en"), ("", "en"), (None, "en"), ("/books", "en"), ("/zh", "zh"), ("/zh/tarot", "zh"), ("/ja/", "ja"), ("/es/books?x=1", "es"),
    ("/esoteric", "en"),
])
def test_language_of_a_page(path, lang):
    assert ga4.language_of(path) == lang


def test_languages_count_contacts_and_orders_by_first_page():
    out = language_totals([{"landing": "/zh/tarot"}, {"landing": "/books"}, {"landing": None}, {}], [{"landing": "/zh"}])
    by = {r["language"]: r for r in out["languages"]}
    assert (by["zh"]["contacts"], by["zh"]["orders"], by["en"]["contacts"], by["es"]["contacts"]) == (1, 1, 1, 0)
    assert out["not_recorded"] == {"contacts": 2, "orders": 0}


def test_languages_without_google_analytics_are_empty_not_zero():
    out = merge_languages(language_totals([{"landing": "/ja"}], []), {"configured": False})
    assert out["analytics"] is False
    assert all(r["visitors"] is None for r in out["languages"])


def test_ga_languages_report(monkeypatch):
    async def fake(client, token, body):
        if body.get("dimensions"):
            return [{"d": ["tarot_reading", "/es/free-tarot"], "m": ["3"]}, {"d": ["sign_language_play", "/tarot"], "m": ["2"]}]
        f = body["dimensionFilter"]
        return [] if "ja" in json.dumps(f) and "notExpression" not in f else [{"d": [], "m": ["7", "20"]}]
    monkeypatch.setattr(ga4, "_report", fake)
    rows = asyncio.run(ga4._languages(None, "t", []))
    by = {r["language"]: r for r in rows}
    assert [r["language"] for r in rows] == ["en", "zh", "ja", "es"]
    assert by["en"]["visitors"] == 7 and by["ja"]["visitors"] == 0
    assert by["es"]["tarot_readings"] == 3 and by["en"]["sign_language_plays"] == 2
    merged = merge_languages(language_totals([], []), {"languages": rows})
    assert merged["analytics"] and merged["languages"][0]["views"] == 20
