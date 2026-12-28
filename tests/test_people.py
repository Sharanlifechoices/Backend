"""Closing the CRM loop: number tags, one card per person, and the 24-hour follow-up rule."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core import rate_limit
from app.core.config import settings
from app.main import app
from app.modules.enquiries.repo import get_enquiries_repo
from app.modules.insights.service import leads_by_number, summarise_health
from app.modules.leads.followup import is_waiting, wants_reply
from app.modules.leads.router import AppDetails, SketchDetails, TarotDetails
from app.modules.people.repo import PeopleRepo, tag_numbers
from app.modules.people.service import build_people

SECRET = "admin-secret-for-tests"
H = {"X-Admin-Secret": SECRET}
NOW = datetime.now(timezone.utc)


def ago(hours):
    return (NOW - timedelta(hours=hours)).isoformat()


@pytest.fixture
def client(monkeypatch, people_repo):
    rate_limit.reset_all()
    monkeypatch.setattr(settings, "admin_secret", SECRET)
    people_repo.rows = {
        "profiles": [{"user_id": "u1", "email": "asha@example.com", "full_name": "Asha Rao", "phone": "+65 9123 4567", "dob": "1990-05-14",
                      "email_verified": True, "is_unsubscribed": False, "channel": "instagram", "created_at": ago(300)}],
        "leads": [
            {"id": "l1", "email": "Asha@Example.com ", "name": "asha", "phone": "", "dob": "2015-01-01", "form": "numbersayso_app", "status": "new",
             "admin_notes": AppDetails(action="pdf").note(), "channel": "", "created_at": ago(400)},
            {"id": "l2", "email": "ben@example.com", "name": "Ben", "phone": "", "dob": None, "form": "contact_us", "status": "new",
             "admin_notes": "", "channel": "google", "created_at": ago(30)},
            {"id": "l3", "email": "cara@example.com", "name": "Cara", "phone": "", "dob": "2000-01-01", "form": "wiztec", "status": "replied",
             "admin_notes": "", "channel": "", "created_at": ago(50)}],
        "enquiries": [
            {"id": "e1", "email": "asha@example.com", "name": "Asha", "phone": "", "country": "Singapore", "status": "booked", "channel": "",
             "source": "website", "guests": 2, "message": "March please", "created_at": ago(100)},
            {"id": "e2", "email": "", "name": "Dev", "phone": "+91 98765 43210", "country": "India", "status": "new", "channel": "", "source": "whatsapp", "created_at": ago(2)}],
        "orders": [{"id": "o1", "email": "asha@example.com", "customer_name": "Asha Rao", "phone": "", "status": "paid", "total_minor": 2775, "currency": "SGD",
                    "channel": "", "created_at": ago(90), "paid_at": ago(89), "order_items": [{"title": "Book 2"}]}],
    }
    people_repo.extra = {"bookings": [], "emails": [
        {"recipient": "asha@example.com", "kind": "purchase", "status": "sent", "created_at": ago(88)},
        {"recipient": "asha@example.com", "kind": "otp-signup", "status": "sent", "created_at": ago(300)}]}
    return TestClient(app)


def test_people_need_admin_sign_in(client):
    assert client.get("/admin/people").status_code in (401, 403)
    assert client.get("/admin/people/card?key=asha@example.com").status_code in (401, 403)


def test_one_card_per_person_matched_by_email(client):
    body = client.get("/admin/people", headers=H).json()
    assert body["total"] == 4
    people = {p["name"]: p for p in body["people"]}
    asha = people["Asha Rao"]
    assert asha["counts"] == {"leads": 1, "enquiries": 1, "orders": 1} and asha["spent"] == [{"currency": "SGD", "minor": 2775}]
    # Her own number comes from the account; the reading she did for someone else is only mentioned.
    assert asha["number"] == 2 and asha["other_numbers"] == [1]
    assert asha["status"] == "customer" and asha["waiting"] is False and asha["channel"] == "instagram"
    assert people["Ben"]["number"] is None and people["Ben"]["waiting"] is True
    assert people["Dev"]["key"] == "enquiries:e2" and people["Dev"]["waiting"] is False  # only 2 hours old
    assert body["counts"]["status"] == {"all": 4, "waiting": 1, "new": 2, "replied": 1, "customer": 1, "closed": 0}


@pytest.mark.parametrize("query,names", [
    ("status=waiting", ["Ben"]), ("status=replied", ["Cara"]), ("number=2", ["Asha Rao"]), ("number=1", []),
    ("q=ASHA@", ["Asha Rao"]), ("q=9876543", ["Dev"]), ("q=india", ["Dev"]), ("q=nobody", []),
])
def test_filters(client, query, names):
    assert [p["name"] for p in client.get(f"/admin/people?{query}", headers=H).json()["people"]] == names


def test_card_shows_the_whole_story_newest_first(client):
    body = client.get("/admin/people/card?key=Asha@example.com", headers=H).json()
    assert [e["type"] for e in body["timeline"]] == ["email", "order", "enquiry", "account", "lead"]  # no sign-up codes
    enquiry = body["timeline"][2]
    assert enquiry["status"] == "customer" and enquiry["id"] == "e1" and "March please" in enquiry["detail"]
    assert body["timeline"][1]["detail"] == "Book 2" and body["timeline"][4]["number"] == 1
    assert client.get("/admin/people/card?key=enquiries:e2", headers=H).json()["person"]["name"] == "Dev"
    assert client.get("/admin/people/card?key=x@example.com", headers=H).status_code == 404
    assert client.get("/admin/people/card?key=team:1", headers=H).status_code == 422


def test_who_expects_an_answer():
    def app_lead(action):
        return {"form": "numbersayso_app", "admin_notes": AppDetails(action=action).note()}
    assert not wants_reply(app_lead("pdf")) and wants_reply(app_lead("whatsapp")) and wants_reply(app_lead("deep_reading"))
    assert not wants_reply({"form": "tarot_app", "admin_notes": TarotDetails().note()})
    assert not wants_reply({"form": "soulmate_sketch", "admin_notes": SketchDetails().note()})
    assert wants_reply({"form": "contact_us"}) and wants_reply({"form": "wiztec"}) and wants_reply({})  # {} = retreat enquiry
    assert is_waiting({"status": "new", "created_at": ago(25)}, NOW) and not is_waiting({"status": "new", "created_at": ago(23)}, NOW)
    assert not is_waiting({"status": "replied", "created_at": ago(99)}, NOW)


def _health(**kw):
    base = dict(now=NOW, profiles=[], enquiries=[], leads=[], orders=[], email_log=[], job_run=None, ga={}, mira={}, whatsapp={}, whatsapp_last=None)
    return next(r for r in summarise_health(**{**base, **kw}) if r["key"] == "replies")


def test_health_warns_after_24_hours():
    assert _health()["state"] == "ok"
    late = _health(enquiries=[{"status": "new", "created_at": ago(80)}, {"status": "new", "created_at": ago(3)}],
                   new_leads=[{"status": "new", "form": "contact_us", "created_at": ago(30)}, {"status": "new", "form": "tarot_app", "created_at": ago(500)}])
    assert late["state"] == "bad"
    assert late["detail"] == "1 retreat enquiry and 1 lead waiting more than 24 hours for an answer. The longest wait is 3 days. See the People tab."


def test_leads_by_number_counts_each_person_once():
    profiles = [{"email": "a@x.com", "dob": "1990-05-14"}]
    leads = [{"id": "1", "email": "A@x.com", "dob": "2000-01-01"}, {"id": "2", "email": "b@x.com", "dob": "2000-01-01"}, {"id": "3", "email": "", "dob": None}]
    enquiries = [{"id": "4", "email": "b@x.com"}, {"id": "5", "email": "c@x.com"}]
    out = leads_by_number(profiles + leads + enquiries, [{"id": "o", "email": "b@x.com"}, {"id": "p", "email": "b@x.com"}], profiles, leads)
    assert {r["number"]: (r["people"], r["buyers"]) for r in out["numbers"] if r["people"] or r["buyers"]} == {2: (1, 0), 4: (1, 1)}
    assert out["unknown"] == {"people": 2, "buyers": 0}


def test_number_tag_on_lists_and_a_failed_lookup_keeps_the_list(client, people_repo):
    class Enquiries:
        def list(self, status, q, limit, offset): return [{"id": "e1", "email": "asha@example.com"}, {"id": "e2", "email": ""}], 2
        def counts(self): return {}
    app.dependency_overrides[get_enquiries_repo] = Enquiries
    try:
        rows = client.get("/admin/retreat-enquiries", headers=H).json()["enquiries"]
    finally:
        app.dependency_overrides.pop(get_enquiries_repo)
    assert [r["number"] for r in rows] == [2, None]

    class Broken:
        def numbers_for(self, emails): raise RuntimeError("down")
    assert tag_numbers([{"email": "a@x.com"}, {"email": "b@x.com", "dob": "2000-01-01"}], Broken()) == [
        {"email": "a@x.com", "number": None}, {"email": "b@x.com", "dob": "2000-01-01", "number": 4}]


class RecordingDb:
    """Answers the repo's Supabase calls from plain lists; enough to run its real query code."""

    def __init__(self, tables): self.tables = tables
    def table(self, name):
        q = RecordingDb(self.tables)
        q.rows = list(self.tables.get(name, []))
        return q
    def select(self, *_): return self
    def order(self, *_, **__): return self
    def limit(self, *_): return self
    def ilike(self, field, value):
        import re
        rx = re.compile("".join("." if c == "_" else re.escape(c) for c in value), re.I)
        self.rows = [r for r in self.rows if rx.fullmatch(r.get(field) or "")]
        return self
    def eq(self, field, value):
        self.rows = [r for r in self.rows if r.get(field) == value]
        return self
    def range(self, a, b):
        self.rows = self.rows[a:b + 1]
        return self
    def execute(self):
        return type("R", (), {"data": self.rows})


def test_repo_pages_past_1000_and_never_mixes_up_similar_emails():
    repo = PeopleRepo.__new__(PeopleRepo)
    repo._db = RecordingDb({"contact_leads": [{"id": str(i), "email": f"p{i}@x.com"} for i in range(2100)]})
    assert len(build_people(repo.everyone(), NOW)) == 2100
    repo._db = RecordingDb({"contact_leads": [{"id": "1", "email": "a_b@x.com"}, {"id": "2", "email": "acb@x.com"}],
                            "orders": [{"id": "9", "email": "A_B@x.com"}]})
    rows = repo.person("a_b@x.com")
    assert [r["id"] for r in rows["leads"]] == ["1"] and [r["id"] for r in rows["orders"]] == ["9"]
    assert repo.person("leads:2")["leads"][0]["email"] == "acb@x.com"
