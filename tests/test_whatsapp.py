"""WhatsApp chats from Telnyx: signed webhook, nothing personal stored, Insights totals."""

import base64
import json
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from app.core import rate_limit
from app.core.config import settings
from app.main import app
from app.modules.insights.service import summarise_whatsapp
from app.modules.whatsapp import service
from app.modules.whatsapp.repo import get_whatsapp_repo

PRIV = Ed25519PrivateKey.generate()
PUB = base64.b64encode(PRIV.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
NOW = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)


def envelope(event_type="message.received", direction="inbound", frm="+6591234567", to="+6588887777", body_type="text", kind="WHATSAPP", eid="ev1"):
    return {"data": {"record_type": "event", "event_type": event_type, "id": eid, "occurred_at": "2026-12-03T08:00:00Z",
                     "payload": {"type": kind, "direction": direction, "from": {"phone_number": frm}, "to": to,
                                 "body": {"type": body_type, "text": {"body": "Hi, private message about my retreat"}}}}}


def signed(env, ts=None):
    raw = json.dumps(env).encode()
    ts = str(ts if ts is not None else int(datetime.now(timezone.utc).timestamp()))
    sig = base64.b64encode(PRIV.sign(f"{ts}|".encode() + raw)).decode()
    return raw, {"telnyx-signature-ed25519": sig, "telnyx-timestamp": ts, "content-type": "application/json"}


class FakeRepo:
    def __init__(self):
        self.saved = []

    def save(self, event):
        self.saved.append(event)


@pytest.fixture
def hook(monkeypatch):
    rate_limit.reset_all()
    monkeypatch.setattr(settings, "telnyx_public_key", PUB)
    repo = FakeRepo()
    app.dependency_overrides[get_whatsapp_repo] = lambda: repo
    yield TestClient(app), repo
    app.dependency_overrides.pop(get_whatsapp_repo, None)


def test_signed_message_is_saved_without_text_or_number(hook):
    client, repo = hook
    raw, h = signed(envelope())
    r = client.post("/webhooks/telnyx", content=raw, headers=h)
    assert r.status_code == 200 and r.json() == {"status": "ok"}
    (ev,) = repo.saved
    assert ev["direction"] == "in" and ev["origin"] == "customer" and ev["event_id"] == "ev1"
    assert "91234567" not in json.dumps(ev) and "private" not in json.dumps(ev)
    assert ev["contact"] == service.contact_key("91234567")  # matches a number typed without +65


def test_bad_or_old_signature_is_rejected(hook):
    client, repo = hook
    raw, h = signed(envelope())
    assert client.post("/webhooks/telnyx", content=raw + b" ", headers=h).status_code == 400
    raw, h = signed(envelope(), ts=int(datetime.now(timezone.utc).timestamp()) - 3600)
    assert client.post("/webhooks/telnyx", content=raw, headers=h).status_code == 400
    assert repo.saved == []


def test_not_connected_means_503(hook, monkeypatch):
    client, _ = hook
    monkeypatch.setattr(settings, "telnyx_public_key", "")
    assert client.post("/webhooks/telnyx", content=b"{}").status_code == 503


@pytest.mark.parametrize("env,expected", [
    (envelope(event_type="message.echo", direction="outbound", frm="+6588887777", to="+6591234567"), ("out", "phone_app")),
    (envelope(event_type="message.sent", direction="outbound", to=[{"phone_number": "+6591234567"}]), ("out", "api")),
    (envelope(kind="SMS"), None),
    (envelope(body_type="revoke"), None),
    (envelope(event_type="message.finalized"), None),
])
def test_event_kinds(env, expected):
    ev = service.to_event(env)
    assert (ev and (ev["direction"], ev["origin"])) == expected
    if ev:
        assert ev["contact"] == service.contact_key("+65 9123 4567")


def at(hours_ago):
    return (NOW - timedelta(hours=hours_ago)).isoformat()


def test_whatsapp_summary():
    a, b, c, d = "a" * 32, "b" * 32, "c" * 32, "d" * 32
    events = [
        {"occurred_at": at(50), "direction": "in", "origin": "customer", "contact": a},
        {"occurred_at": at(49), "direction": "in", "origin": "customer", "contact": a},
        {"occurred_at": at(48), "direction": "out", "origin": "phone_app", "contact": a},   # replied after 2 h
        {"occurred_at": at(30), "direction": "in", "origin": "customer", "contact": b},     # never answered (>24 h)
        {"occurred_at": at(1), "direction": "in", "origin": "customer", "contact": c},      # still waiting, < 24 h
        {"occurred_at": at(24 * 40), "direction": "in", "origin": "customer", "contact": d},  # previous period
    ]
    out = summarise_whatsapp(days=30, now=NOW, events=events, new_contacts=[{"contact": b, "first_seen": at(30)}], known={a})
    assert out["messages_in"] == 4 and out["messages_in_previous"] == 1 and out["messages_out"] == 1 and out["from_phone"] == 1
    assert out["people"] == 3 and out["customers"] == 1 and out["new_contacts"] == 1
    assert out["median_reply_minutes"] == 120.0 and out["answered_24h_pct"] == 33 and out["waiting_over_24h"] == 1
    assert sum(d["in"] for d in out["series"]) == 4


def test_insights_show_whatsapp_once_connected(monkeypatch):
    from tests.test_insights import FakeInsightsRepo, H, SECRET
    from app.modules.insights.repo import get_insights_repo

    rate_limit.reset_all()
    monkeypatch.setattr(settings, "admin_secret", SECRET)
    monkeypatch.setattr(settings, "telnyx_public_key", PUB)

    class Repo(FakeInsightsRepo):
        def whatsapp_events(self, since):
            return [{"occurred_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(), "direction": "in", "origin": "customer",
                     "contact": service.contact_key("11112222")}]

    app.dependency_overrides[get_insights_repo] = Repo
    try:
        body = TestClient(app).get("/admin/insights?days=7", headers=H).json()
    finally:
        app.dependency_overrides.pop(get_insights_repo, None)
    assert body["whatsapp"]["messages_in"] == 1 and body["whatsapp"]["customers"] == 1 and body["setup"]["whatsapp"] is True
