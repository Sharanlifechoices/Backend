"""Customers' personal details never reach the production logs."""

from __future__ import annotations

import asyncio
import json
import logging
import sys

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core import email as email_module
from app.core.admin_auth import AdminIdentity, require_admin
from app.core.config import settings
from app.core.http_logging import async_hooks_for
from app.core.logging_setup import JsonFormatter, log_event, redact
from app.core.rate_limit import reset_all
from app.main import app
from app.modules.leads.repo import get_leads_repo

PERSON = {"name": "Asha Verma", "email": "asha.verma@example.com", "phone": "+6591234567", "dob": "1970-01-31"}
DETAILS = [*PERSON.values(), "Asha", "Verma"]


class FakeLeads:
    def create(self, row):
        return {"id": "lead-1", **row}

    def list(self, status, q, limit, offset):
        return [{"id": "lead-1", **PERSON}], 1

    def counts(self):
        return {}


@pytest.fixture
def production(monkeypatch):
    reset_all()
    monkeypatch.setattr(settings, "env", "production")
    # The live site sends through Resend. Mock mode prints whole emails on purpose, so it is not used here.
    monkeypatch.setattr(settings, "email_mode", "resend")
    monkeypatch.setattr(settings, "resend_api_key", "re_test")
    client, sent = httpx.AsyncClient, []

    def resend(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "email-1"})

    monkeypatch.setattr(email_module.httpx, "AsyncClient", lambda **kw: client(**{"transport": httpx.MockTransport(resend), **kw}))
    app.dependency_overrides[get_leads_repo] = lambda: FakeLeads()
    app.dependency_overrides[require_admin] = lambda: AdminIdentity(via="personal", role="owner", email="owner@example.com")
    test_client = TestClient(app)
    test_client.sent = sent
    yield test_client
    for dep in (get_leads_repo, require_admin):
        app.dependency_overrides.pop(dep, None)


def _text(caplog) -> str:
    return "\n".join(JsonFormatter().format(r) for r in caplog.records)


def test_a_lead_and_the_crm_list_leave_no_personal_details_in_the_logs(production, caplog):
    with caplog.at_level(logging.DEBUG):
        assert production.post("/contact-leads", json={**PERSON, "contact_consent": True}).status_code == 201
        listed = production.get("/admin/contact-leads", params={"q": "Asha Verma"})
        assert production.post("/contact-leads", json={**PERSON, "contact_consent": False}).status_code == 422
    assert listed.json()["leads"][0]["email"] == PERSON["email"]  # the CRM itself still shows everything
    assert PERSON["name"] in production.sent[0]["html"]  # and the team email really went out
    text = _text(caplog)
    assert "<-- 201 POST /contact-leads" in text and "request_bytes" in text  # still useful for finding faults
    for detail in DETAILS:
        assert detail not in text


def test_outgoing_calls_leave_no_personal_details_in_the_logs(production, caplog):
    async def run():
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json=[PERSON]))
        async with httpx.AsyncClient(transport=transport, event_hooks=async_hooks_for("supabase")) as client:
            return await client.post("https://db.example.com/rest/v1/contact_leads", json=PERSON)

    with caplog.at_level(logging.DEBUG):
        assert asyncio.run(run()).json() == [PERSON]
    text = _text(caplog)
    assert "supabase" in text
    for detail in DETAILS:
        assert detail not in text


def test_event_emails_are_masked_only_in_production(production, caplog, monkeypatch):
    with caplog.at_level(logging.INFO):
        log_event(logging.getLogger("t"), "unsubscribed", {"email": PERSON["email"], "key": f"x:{PERSON['email']}"})
    assert json.loads(_text(caplog))["data"]["email"] == "as***@example.com"
    monkeypatch.setattr(settings, "env", "development")
    assert redact({"email": PERSON["email"]})["email"] == PERSON["email"]


def _failure() -> logging.LogRecord:
    class DatabaseError(Exception):
        code = "23505"

    try:
        try:
            raise ValueError(f"bad value {PERSON['name']}")
        except ValueError as exc:
            raise DatabaseError(f"cannot save {PERSON}") from exc
    except DatabaseError:
        return logging.getLogger("t").makeRecord("t", logging.ERROR, __file__, 1, "failed for %s", (PERSON["email"],), sys.exc_info())


def test_error_logs_keep_the_place_and_type_but_not_the_text(production, monkeypatch):
    line = JsonFormatter().format(_failure())
    for detail in DETAILS:
        assert detail not in line
    exc = json.loads(line)["exc"]
    assert "DatabaseError (code 23505)" in exc and "ValueError" in exc and "test_private_logs.py" in exc
    monkeypatch.setattr(settings, "env", "development")
    assert PERSON["name"] in JsonFormatter().format(_failure())
