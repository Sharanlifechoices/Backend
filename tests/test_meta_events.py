"""Meta Conversions API: off by default, consent only, and never any personal details."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.core import meta_events, rate_limit
from app.core.config import settings
from app.main import app
from app.modules.enquiries.repo import get_enquiries_repo
from app.modules.leads.repo import get_leads_repo
from tests.test_enquiries import FORM, FakeEnquiriesRepo
from tests.test_orders import ctx, pay_sig, start  # noqa: F401 (ctx is a fixture)

META = {"event_id": "3f1c2b5e-0000-4000-8000-000000000001", "fbp": "fb.1.1798000000000.1234567890", "fbc": "fb.1.1798000000000.AbC_d-1"}
LEAD = {"name": "Asha Verma", "email": "asha.verma@example.com", "phone": "+6591234567", "dob": "1970-01-31",
        "contact_consent": True, "form": "numbersayso_app", "details": {"number": 4, "birth_place": "Delhi"}}


class FakeLeads:
    def __init__(self):
        self.rows = []

    def create(self, row):
        self.rows.append(row)
        return {"id": "lead-1", **row}


@pytest.fixture
def sent(monkeypatch):
    """Meta is switched on, with the network call replaced."""
    rate_limit.reset_all()
    monkeypatch.setattr(settings, "meta_pixel_id", "1234567890")
    monkeypatch.setattr(settings, "meta_capi_token", "secret-token")
    monkeypatch.setattr(settings, "frontend_url", "https://www.my-lifechoices.com")
    out = []

    async def fake_post(payload):
        out.append(payload)
        return 200

    monkeypatch.setattr(meta_events, "_post", fake_post)
    return out


@pytest.fixture
def leads():
    repo = FakeLeads()
    app.dependency_overrides[get_leads_repo] = lambda: repo
    client = TestClient(app)
    client.repo = repo
    yield client
    app.dependency_overrides.pop(get_leads_repo, None)


def test_a_consented_lead_is_reported_without_personal_details(sent, leads):
    assert leads.post("/contact-leads", json={**LEAD, "meta": META}, headers={"User-Agent": "TestBrowser/1"}).status_code == 201
    (payload,) = sent
    (event,) = payload["data"]
    assert set(payload) == {"data", "access_token"}
    assert event.pop("event_time") > 1_700_000_000
    assert event == {
        "event_name": "Lead", "event_id": META["event_id"], "action_source": "website",
        "event_source_url": "https://www.my-lifechoices.com/free-reading",
        "user_data": {"client_user_agent": "TestBrowser/1", "fbp": META["fbp"], "fbc": META["fbc"]},
    }
    assert "meta" not in leads.repo.rows[0] and META["fbp"] not in json.dumps(leads.repo.rows[0])


def test_nothing_is_sent_without_consent_or_while_switched_off(sent, leads, monkeypatch):
    assert leads.post("/contact-leads", json=LEAD).status_code == 201  # no yes to ad cookies: no meta object
    assert leads.post("/contact-leads", json={**LEAD, "form": "wiztec", "meta": META}).status_code == 201
    assert leads.post("/contact-leads", json={**LEAD, "company": "bot", "meta": META}).status_code == 201
    monkeypatch.setattr(settings, "meta_capi_token", "")
    assert leads.post("/contact-leads", json={**LEAD, "meta": META}).status_code == 201
    assert sent == []


@pytest.mark.parametrize("meta", [{"event_id": "x", "fbp": "asha@example.com"}, {"event_id": 5, "fbp": None}, {}])
def test_bad_tracking_values_never_block_a_lead(sent, leads, meta):
    assert leads.post("/contact-leads", json={**LEAD, "meta": meta}).status_code == 201
    assert sent == [] and len(leads.repo.rows) == 1


def test_meta_being_down_never_blocks_a_lead(sent, leads, monkeypatch):
    async def broken(payload):
        raise OSError("no network")

    monkeypatch.setattr(meta_events, "_post", broken)
    assert leads.post("/contact-leads", json={**LEAD, "meta": META}).status_code == 201


def test_retreat_enquiry_is_reported(sent, monkeypatch):
    monkeypatch.setattr(settings, "retreat_notify_emails", "")
    app.dependency_overrides[get_enquiries_repo] = lambda: FakeEnquiriesRepo()
    try:
        assert TestClient(app).post("/retreat-enquiries", json={**FORM, "meta": META}).status_code == 201
    finally:
        app.dependency_overrides.pop(get_enquiries_repo, None)
    assert sent[0]["data"][0]["event_source_url"].endswith("/retreats")
    assert "asha" not in json.dumps(sent).lower()


def test_paid_order_is_reported_with_its_value_and_order_id(sent, ctx):  # noqa: F811
    order = start(ctx)
    body = {"razorpay_order_id": order["razorpay_order_id"], "razorpay_payment_id": "pay_1",
            "razorpay_signature": "bad", "meta": META}
    assert ctx.post("/checkout/verify", json=body).status_code == 400
    assert sent == []  # an unverified payment is never reported
    body["razorpay_signature"] = pay_sig(order["razorpay_order_id"], "pay_1")
    assert ctx.post("/checkout/verify", json=body).status_code == 200
    event = sent[0]["data"][0]
    assert event["event_name"] == "Purchase" and event["event_id"] == order["order_id"]
    assert event["custom_data"] == {"value": 123.75, "currency": "SGD"}
    assert "a@b.c" not in json.dumps(sent) and "Numbers" not in json.dumps(sent)
    body.pop("meta")
    assert ctx.post("/checkout/verify", json=body).status_code == 200
    assert len(sent) == 1


def test_test_event_code_is_added_only_when_set(sent, leads, monkeypatch):
    monkeypatch.setattr(settings, "meta_test_event_code", "TEST123")
    leads.post("/contact-leads", json={**LEAD, "meta": META})
    assert sent[0]["test_event_code"] == "TEST123"
