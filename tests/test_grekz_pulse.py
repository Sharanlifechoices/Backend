import asyncio
from datetime import datetime, timezone

import pytest

from app.core.config import settings
from app.modules.jobs import service
from app.modules.insights import ga4, mira
from tests.test_insights import FakeInsightsRepo
from tests.test_jobs import FakeJobsRepo, FakeLog, FakeSuppressions


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(settings, "ga4_property_id", "")
    monkeypatch.setattr(settings, "elevenlabs_api_key", "")
    monkeypatch.setattr(settings, "telnyx_public_key", "")
    sent = []

    async def fake_send(**kw):
        sent.append(kw)
        return type("R", (), {"provider_id": "x"})()

    monkeypatch.setattr(service, "send_email", fake_send)
    return sent


def run(insights, log):
    return asyncio.run(service.run_daily(FakeJobsRepo(), log, FakeSuppressions(), now=datetime.now(timezone.utc), insights=insights))


def test_pulse_is_off_until_an_address_is_set(offline, monkeypatch):
    monkeypatch.setattr(settings, "grekz_pulse_emails", "")
    out = run(FakeInsightsRepo(), FakeLog())
    assert "grekz_pulse" not in out and not offline


def test_pulse_goes_once_a_day_with_totals_only(offline, monkeypatch):
    monkeypatch.setattr(settings, "grekz_pulse_emails", "owner@example.com")
    log = FakeLog()
    out = run(FakeInsightsRepo(), log)
    assert out["grekz_pulse"]["sent"] == 1
    mail = offline[0]
    assert mail["to"] == "owner@example.com" and mail["subject"].startswith("GREKZ daily pulse - ")
    assert "GREKZ-PULSE-JSON" in mail["html"] and "Last 7 days" in mail["html"]
    for secret in ("secret-person", "1990-05-14", "+65 1"):
        assert secret not in mail["html"]
    run(FakeInsightsRepo(), log)  # a second run the same day sends nothing new
    assert len(offline) == 1


def test_a_broken_pulse_does_not_stop_the_other_jobs(offline, monkeypatch):
    monkeypatch.setattr(settings, "grekz_pulse_emails", "owner@example.com")

    class Broken(FakeInsightsRepo):
        def orders(self, since):
            raise RuntimeError("db down")

    out = run(Broken(), FakeLog())
    assert out["grekz_pulse"] == {"error": "RuntimeError"} and "birthdays" in out
