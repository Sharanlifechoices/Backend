import pytest
from fastapi.testclient import TestClient

from app.core import rate_limit
from app.core.config import settings
from app.core.email_templates import retreat_ack_email, retreat_notify_email
from app.main import app
from app.modules.enquiries import router as enq
from app.modules.enquiries.repo import get_enquiries_repo

SECRET = "admin-secret-for-tests"
H = {"X-Admin-Secret": SECRET}

FORM = {
    "name": "  Asha Rao ", "email": "Asha@Example.com", "phone": "+65 9123 4567", "country": "Singapore",
    "preferred_dates": "March 2027", "guests": 2, "room": "twin", "message": "Is it suitable for beginners?",
    "contact_consent": True,
}


class FakeEnquiriesRepo:
    def __init__(self):
        self.rows: dict[str, dict] = {}
        self.marked: list[tuple[str, str]] = []

    def create(self, row):
        rid = f"enq-{len(self.rows) + 1}"
        full = {"status": "new", "admin_notes": "", "created_at": "2026-12-02T00:00:00Z", **row, "id": rid}
        self.rows[rid] = full
        return dict(full)

    def get(self, enquiry_id):
        return self.rows.get(enquiry_id)

    def list(self, status, q, limit, offset):
        rows = [r for r in self.rows.values() if not status or r["status"] == status]
        return rows, len(rows)

    def counts(self):
        return {s: sum(1 for r in self.rows.values() if r["status"] == s) for s in ("new", "replied", "booked", "closed")}

    def update(self, enquiry_id, changes):
        r = self.rows.get(enquiry_id)
        if r:
            r.update(changes)
        return r

    def mark(self, enquiry_id, column):
        self.marked.append((enquiry_id, column))


@pytest.fixture
def c(monkeypatch):
    rate_limit.reset_all()
    monkeypatch.setattr(settings, "admin_secret", SECRET)
    monkeypatch.setattr(settings, "retreat_notify_emails", "team@example.com, sharan@example.com")
    repo, sent = FakeEnquiriesRepo(), []

    async def fake_send(**kw):
        if kw["to"].startswith("fail"):
            raise RuntimeError("resend 500")
        sent.append(kw)

    monkeypatch.setattr(enq, "send_email", fake_send)
    app.dependency_overrides[get_enquiries_repo] = lambda: repo
    client = TestClient(app)
    client.repo, client.sent = repo, sent
    yield client
    app.dependency_overrides.pop(get_enquiries_repo, None)


# ---- website form ------------------------------------------------------------------------
def test_website_enquiry_is_saved_and_emails_go_out(c):
    r = c.post("/retreat-enquiries", json={**FORM, "marketing_consent": True})
    assert r.status_code == 201 and r.json()["received"] is True
    row = c.repo.rows[r.json()["id"]]
    assert row["name"] == "Asha Rao" and row["email"] == "asha@example.com"
    assert row["source"] == "website" and row["status"] == "new"
    assert row["contact_consent"] is True and row["marketing_consent"] is True
    assert row["consent_text"].startswith(enq.CONTACT_CONSENT_TEXT) and enq.MARKETING_CONSENT_TEXT in row["consent_text"]
    kinds = [(m["kind"], m["to"]) for m in c.sent]
    assert kinds == [("retreat-ack", "asha@example.com"), ("retreat-notify", "team@example.com"), ("retreat-notify", "sharan@example.com")]
    assert c.sent[1]["reply_to"] == "asha@example.com"  # Sharan can reply straight to the guest
    assert set(c.repo.marked) == {(row["id"], "acknowledged_at"), (row["id"], "notified_at")}


def test_marketing_consent_is_never_assumed(c):
    r = c.post("/retreat-enquiries", json=FORM)
    assert c.repo.rows[r.json()["id"]]["marketing_consent"] is False


def test_contact_consent_is_required(c):
    r = c.post("/retreat-enquiries", json={**FORM, "contact_consent": False})
    assert r.status_code == 422 and "tick the box" in r.json()["detail"][0]["msg"]
    assert not c.repo.rows and not c.sent


@pytest.mark.parametrize("field,value", [("email", ""), ("email", "not-an-email"), ("name", "  "), ("room", "suite"), ("guests", 0)])
def test_bad_input_is_rejected(c, field, value):
    assert c.post("/retreat-enquiries", json={**FORM, field: value}).status_code == 422
    assert not c.repo.rows


def test_honeypot_saves_nothing_but_looks_fine(c):
    r = c.post("/retreat-enquiries", json={**FORM, "company": "Spam Inc"})
    assert r.status_code == 201 and r.json() == {"received": True}
    assert not c.repo.rows and not c.sent


def test_email_failure_never_loses_the_enquiry(c, monkeypatch):
    async def broken(**kw):
        raise RuntimeError("resend down")
    monkeypatch.setattr(enq, "send_email", broken)
    r = c.post("/retreat-enquiries", json=FORM)
    assert r.status_code == 201 and len(c.repo.rows) == 1 and not c.repo.marked


def test_rate_limited_per_email(c):
    for _ in range(3):
        assert c.post("/retreat-enquiries", json=FORM).status_code == 201
    assert c.post("/retreat-enquiries", json=FORM).status_code == 429


def test_emails_never_quote_prices_or_dates():
    e = {**FORM, "name": "Asha Rao", "source": "website", "marketing_consent": False}
    for subject, html in (retreat_ack_email(e), retreat_notify_email(e, "https://x/secretadmin")):
        assert "$" not in html and "USD" not in html
    assert "<script>" not in retreat_ack_email({**e, "message": "<script>x</script>"})[1]


# ---- admin -------------------------------------------------------------------------------
ADMIN = [("GET", "/admin/retreat-enquiries"), ("POST", "/admin/retreat-enquiries"),
         ("GET", "/admin/retreat-enquiries/x"), ("PATCH", "/admin/retreat-enquiries/x")]


@pytest.mark.parametrize("method,path", ADMIN)
def test_admin_routes_need_sign_in(c, method, path):
    assert c.request(method, path, json={}).status_code in (401, 403)


def test_admin_lists_with_counts_and_filters(c):
    c.post("/retreat-enquiries", json=FORM)
    c.post("/admin/retreat-enquiries", json={"name": "Ravi", "phone": "+91 98", "source": "whatsapp", "status": "replied"}, headers=H)
    body = c.get("/admin/retreat-enquiries", headers=H).json()
    assert body["total"] == 2 and body["counts"] == {"new": 1, "replied": 1, "booked": 0, "closed": 0}
    only_new = c.get("/admin/retreat-enquiries?status=new", headers=H).json()
    assert [e["name"] for e in only_new["enquiries"]] == ["Asha Rao"]


def test_admin_logs_a_whatsapp_enquiry_without_emailing(c):
    r = c.post("/admin/retreat-enquiries", json={"name": "Ravi", "phone": "+91 98", "source": "whatsapp"}, headers=H)
    assert r.status_code == 201 and r.json()["source"] == "whatsapp" and r.json()["marketing_consent"] is False
    assert not c.sent


def test_admin_entry_needs_a_way_to_reach_the_person(c):
    assert c.post("/admin/retreat-enquiries", json={"name": "Ravi"}, headers=H).status_code == 422
    r = c.post("/admin/retreat-enquiries", json={"name": "Ravi", "phone": "1", "send_acknowledgement": True}, headers=H)
    assert r.status_code == 422


def test_admin_can_send_the_thank_you_when_asked(c):
    r = c.post("/admin/retreat-enquiries", json={"name": "Mia", "email": "mia@example.com", "source": "mira", "send_acknowledgement": True}, headers=H)
    assert r.status_code == 201
    assert [m["kind"] for m in c.sent] == ["retreat-ack", "retreat-notify", "retreat-notify"]


def test_admin_changes_status_and_notes(c):
    rid = c.post("/retreat-enquiries", json=FORM).json()["id"]
    r = c.patch(f"/admin/retreat-enquiries/{rid}", json={"status": "booked", "admin_notes": " Paid deposit by bank "}, headers=H)
    assert r.status_code == 200
    row = c.repo.rows[rid]
    assert row["status"] == "booked" and row["admin_notes"] == "Paid deposit by bank" and row["status_changed_by"] == "shared-secret"
    assert c.patch(f"/admin/retreat-enquiries/{rid}", json={"status": "maybe"}, headers=H).status_code == 422
    assert c.patch(f"/admin/retreat-enquiries/{rid}", json={}, headers=H).status_code == 400
    assert c.patch("/admin/retreat-enquiries/nope", json={"status": "closed"}, headers=H).status_code == 404
