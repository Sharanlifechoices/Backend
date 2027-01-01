"""Mira on WhatsApp (session bookings only): whom she answers, what her tools do, and the payment-link webhook."""

import asyncio
import hashlib
import hmac
import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.rate_limit import reset_all
from app.core.scheduling import SLOTS, is_open_day, slot_start, today_sgt
from app.main import app
from app.modules.catalog.repo import get_catalog_repo
from app.modules.mira import access, brain, reminders, service, telnyx, tools
from app.modules.mira.prompt import system_prompt
from app.modules.mira.repo import MiraRepo, get_mira_repo, slot_key
from app.modules.mira.tools import Context
from app.modules.orders import service as orders_service
from app.modules.whatsapp.service import customer_text
from tests.test_orders import CATALOG, WEBHOOK_SECRET, FakeCatalog

PHONE = "+6591234567"
START = access.START_TEXT


def day(n=1):
    """The n-th open day after today (every slot still ahead), as YYYY-MM-DD."""
    ahead = [d for d in (today_sgt() + timedelta(days=k) for k in range(1, 31)) if is_open_day(d)]
    return ahead[n - 1].isoformat()


class FakeMiraRepo:
    def __init__(self, sharan=False, handover=False, bookings=()):
        self.rows, self.sharan, self.handover, self.bookings = [], sharan, handover, list(bookings)
        self.clash = False  # True: somebody else already holds the time

    def chat_is_open(self, contact):
        return any(r["role"] == "assistant" for r in self.history(contact))

    def coming_bookings(self, phone):
        return [dict(b) for b in self.bookings if access.same_person(phone, b["phone"])]

    def _row(self, booking_id):
        return next(b for b in self.bookings if b["id"] == booking_id)

    def confirm(self, booking):
        if self.clash:
            return False
        self._row(booking["id"])["status"] = "confirmed"
        return True

    def move(self, booking, day, slot):
        if self.clash:
            return False
        self._row(booking["id"]).update(booking_date=day, slot=slot, status="confirmed")
        return True

    def save_details(self, booking_id, details):
        self._row(booking_id)["reading_details"] = details

    def bookings_on(self, days):
        return [dict(b) for b in self.bookings if b["booking_date"] in days and b["status"] != "cancelled"]

    def claim_reminder(self, booking):
        row = self._row(booking["id"])
        if row.get("reminded_for") == slot_key(booking):
            return False
        row["reminded_for"] = slot_key(booking)
        return True

    def release_reminder(self, booking):
        self._row(booking["id"])["reminded_for"] = ""

    def set_reminder(self, booking_id, wanted):
        self._row(booking_id)["whatsapp_ok"] = wanted

    def set_coming(self, booking):
        self._row(booking["id"])["coming_for"] = slot_key(booking)

    def birth_date_on_file(self, user_id):
        return "1980-02-03" if user_id == "u1" else ""

    def history(self, contact):
        return [r for r in self.rows if r["contact"] == contact]

    def add(self, contact, role, content):
        self.rows.append({"contact": contact, "role": role, "content": content})

    def sharan_replied_since(self, contact, since):
        return self.sharan

    def handed_over_since(self, contact, since):
        return self.handover


class FakeLinks:
    def __init__(self):
        self.calls = []

    async def create_payment_link(self, amount, currency, reference_id, description, customer, expire_by, notes):
        self.calls.append({"amount": amount, "currency": currency, "reference_id": reference_id, "customer": customer})
        return {"id": "plink_1", "short_url": "https://rzp.io/rzp/abc"}


@pytest.fixture
def on(monkeypatch):
    for k, v in (("mira_whatsapp", "on"), ("telnyx_api_key", "t"), ("anthropic_api_key", "a"),
                 ("whatsapp_business_number", "+6589220656"), ("mira_notify_emails", "team@x.com")):
        monkeypatch.setattr(settings, k, v)
    sent, mails = [], []

    async def fake_send(to, text):
        sent.append((to, text))

    async def fake_mail(**kw):
        mails.append(kw)

    monkeypatch.setattr(service, "send_text", fake_send)
    monkeypatch.setattr(tools, "send_email", fake_mail)
    return sent, mails


def context(orders_repo, mira=None):
    return Context(phone=PHONE, catalog=FakeCatalog(), orders=orders_repo, razorpay=FakeLinks(), mira=mira or FakeMiraRepo())


def booked(**over):
    return {"id": "b1", "service_title": "Numerology Session", "booking_date": day(), "slot": "1:00 AM", "status": "pending", "phone": PHONE,
            "name": "Asha", "user_id": None, "timezone": "Europe/London", **over}


def model_says(monkeypatch, *answers):
    """Each answer is either text or a list of (tool, input) calls."""
    queue, seen = list(answers), []

    async def fake_call(messages):
        seen.append(messages)
        a = queue.pop(0)
        if isinstance(a, str):
            return {"content": [{"type": "text", "text": a}]}
        return {"content": [{"type": "tool_use", "id": f"t{n}", "name": t, "input": i} for n, (t, i) in enumerate(a)]}

    monkeypatch.setattr(brain, "_call", fake_call)
    return seen


# ---- when Mira speaks -----------------------------------------------------------------------
def test_customer_text_reads_only_new_customer_texts():
    env = {"data": {"event_type": "message.received", "payload": {"type": "WHATSAPP", "from": {"phone_number": PHONE},
                                                                   "body": {"type": "text", "text": {"body": " Hi Mira "}}}}}
    assert customer_text(env) == (PHONE, "Hi Mira")
    env["data"]["event_type"] = "message.echo"
    assert customer_text(env) is None


def test_off_by_default(orders_repo):
    assert asyncio.run(service.handle_message(PHONE, START, FakeMiraRepo(), context(orders_repo))) is None


def test_quiet_while_sharan_is_chatting_or_after_handover(on, monkeypatch, orders_repo):
    sent, _ = on
    model_says(monkeypatch, "hi")
    for repo in (FakeMiraRepo(sharan=True), FakeMiraRepo(handover=True)):
        assert asyncio.run(service.handle_message(PHONE, START, repo, context(orders_repo))) is None
    assert asyncio.run(service.handle_message("+65 8922 0656", "note to self", FakeMiraRepo(), context(orders_repo))) is None
    assert sent == []


def test_replies_and_remembers(on, monkeypatch, orders_repo):
    sent, _ = on
    seen = model_says(monkeypatch, "Namaste! I'm Mira.", "Of course.")
    repo = FakeMiraRepo()
    asyncio.run(service.handle_message(PHONE, START, repo, context(orders_repo)))
    asyncio.run(service.handle_message(PHONE, "can you help?", repo, context(orders_repo)))
    assert sent == [(PHONE, "Namaste! I'm Mira."), (PHONE, "Of course.")]
    assert [m["role"] for m in seen[1]] == ["user", "assistant", "user"]


def test_model_failure_sends_a_kind_fallback(on, monkeypatch, orders_repo):
    sent, _ = on

    async def boom(messages):
        raise brain.BrainError("down")

    monkeypatch.setattr(brain, "_call", boom)
    asyncio.run(service.handle_message(PHONE, START, FakeMiraRepo(), context(orders_repo)))
    assert sent and sent[0][1] == brain.FALLBACK


def test_silent_with_everyone_who_is_not_booking(on, monkeypatch, orders_repo):
    """Sharan's own number: friends and family get no answer, nothing is stored and Claude never sees the text."""
    sent, _ = on
    seen = model_says(monkeypatch)
    repo = FakeMiraRepo(bookings=[booked(phone="+6590000000")])
    for text in ("Hey, dinner tonight?", "Mira, qué bonito", "reading a good book"):
        assert asyncio.run(service.handle_message(PHONE, text, repo, context(orders_repo, repo))) is None
    assert (sent, repo.rows, seen) == ([], [], [])


def test_answers_a_person_with_a_coming_session(on, monkeypatch, orders_repo):
    sent, _ = on
    seen = model_says(monkeypatch, [("my_booking", {"timezone": "Europe/London"})], "See you then.")
    repo = FakeMiraRepo(bookings=[booked(booking_date="2027-01-05"), booked(id="b2", phone="+6590000000", service_title="Someone else")])
    asyncio.run(service.handle_message(PHONE, "when is my session?", repo, context(orders_repo, repo)))
    told = json.loads(seen[1][-1]["content"][0]["content"])["coming_sessions"]
    assert told == [{"booking_id": "b1", "session": "Numerology Session", "booked_by": "Asha", "status": "confirmed", "reading_is_for": "Asha",
                     "still_needed_for_the_reading": ["birth_date", "birth_time", "birth_place"], "whatsapp_reminder": "not available",
                     "when": "Tue 05 Jan 2027, 1:00 AM Singapore time (Mon 04 Jan 2027, 5:00 PM in London)"}]
    assert sent == [(PHONE, "See you then.")]


@pytest.mark.parametrize("saved, same", [
    ("+65 9123 4567", True), ("91234567", True), ("6591234567", True), ("0065 9123-4567", True),
    ("+47 91234567", False), ("4791234567", False), ("+91234567", False), ("+6591234568", False), ("1234567", False), ("", False),
])
def test_booking_details_need_the_same_full_number(saved, same):
    assert access.same_person(PHONE, saved) is same


def test_eight_digits_without_a_country_code_are_not_a_foreign_number():
    assert access.same_person("+4791234567", "91234567") is False


def test_ask_mira_link_only_while_she_is_on(monkeypatch):
    client = TestClient(app)
    assert client.get("/mira/whatsapp").json() == {"url": "", "reminders": False}
    for k in ("telnyx_api_key", "anthropic_api_key"):
        monkeypatch.setattr(settings, k, "x")
    monkeypatch.setattr(settings, "mira_whatsapp", "on")
    url = client.get("/mira/whatsapp").json()["url"]
    assert url.startswith("https://wa.me/6589220656?text=Hi%20Mira") and url.endswith("%23reading")
    assert access.asked_for_mira(START)


# ---- tools ----------------------------------------------------------------------------------
def test_only_session_tools_and_only_sessions(orders_repo):
    assert {t["name"] for t in tools.TOOLS} == set(tools.RUN) == {
        "list_sessions", "open_times", "create_payment", "my_booking", "move_booking", "save_reading_details",
        "set_reminder", "confirm_coming", "pass_to_sharan"}
    assert [i["item_id"] for i in asyncio.run(tools.list_sessions(context(orders_repo)))["sessions"]] == ["svc-n"]
    assert "Tuesdays and Thursdays" in system_prompt() and "EUR" not in system_prompt()


def test_open_times_on_both_clocks(orders_repo):
    ctx = context(orders_repo)
    orders_repo.blocked[day()] = [SLOTS[0]]
    out = asyncio.run(tools.open_times(ctx, timezone="Asia/Tokyo", date=day()))["days"][0]
    assert [o["time"] for o in out["open"]] == SLOTS[1:] and "4:00 AM in Tokyo" in out["open"][0]["their_time"]
    days = asyncio.run(tools.open_times(ctx, timezone="Asia/Singapore"))["days"]
    assert len(days) == 4 and all(d["singapore_day"][:3] in ("Tue", "Thu") for d in days)
    assert days[-1]["open"][0]["their_time"] == "same as Singapore"
    assert "error" in asyncio.run(tools.open_times(ctx, timezone="Mars/Base"))
    closed = next(d for d in (today_sgt() + timedelta(days=k) for k in range(1, 5)) if not is_open_day(d)).isoformat()
    assert "Tuesdays" in asyncio.run(tools.open_times(ctx, timezone="Asia/Tokyo", date=closed))["error"]


def pay(ctx, **over):
    return asyncio.run(tools.create_payment(ctx, **{"item_id": "svc-n", "date": day(), "time": SLOTS[0], "timezone": "Europe/London",
                                                    "name": "Asha", "email": "a@x.com", **over}))


def test_books_a_session_with_a_payment_link(on, monkeypatch, orders_repo):
    sent, _ = on
    ctx = context(orders_repo)
    model_says(monkeypatch, [("open_times", {"timezone": "Europe/London"})],
               [("create_payment", {"item_id": "svc-n", "date": day(), "time": SLOTS[1], "timezone": "Europe/London",
                                    "name": "Asha", "email": "ASHA@x.com"})],
               "Here is your link: https://rzp.io/rzp/abc")
    asyncio.run(service.handle_message(PHONE, START, FakeMiraRepo(), ctx))
    order = orders_repo.orders[0]
    assert order["source"] == "whatsapp" and order["phone"] == PHONE and order["email"] == "asha@x.com"
    assert order["total_minor"] == 9600 and order["channel"] == "whatsapp" and order["razorpay_payment_link_id"] == "plink_1"
    assert order["attribution"]["timezone"] == "Europe/London"
    assert ctx.razorpay.calls[0]["reference_id"] == order["id"] and sent[0][1].endswith("abc")


def test_payment_refuses_taken_or_closed_times_other_items_and_missing_details(orders_repo):
    ctx = context(orders_repo)
    orders_repo.blocked[day()] = [SLOTS[0]]
    assert "no longer open" in pay(ctx)["error"]
    for bad in ({"item_id": "book-1", "time": SLOTS[1]}, {"item_id": "retreat"}, {"email": "nope"}, {"name": " "},
                {"date": (today_sgt() + timedelta(days=60)).isoformat()}, {"time": "2:00 PM"}, {"timezone": ""}):
        assert "error" in pay(ctx, **bad), bad
    assert orders_repo.orders == []


def test_pass_to_sharan(on, monkeypatch, orders_repo):
    _, mails = on
    model_says(monkeypatch, [("pass_to_sharan", {"reason": "says SharanJi cancelled"})], "The team will reply here.")
    repo = FakeMiraRepo()
    asyncio.run(service.handle_message(PHONE, START, repo, context(orders_repo, repo)))
    assert repo.rows[-1]["content"]["handover"] is True
    assert (mails[-1]["kind"], mails[-1]["to"]) == ("mira-handover", "team@x.com")


def test_moves_own_booking_to_an_open_time_and_tells_the_team(on, orders_repo):
    _, mails = on
    repo = FakeMiraRepo(bookings=[booked()])
    ctx = context(orders_repo, repo)
    out = asyncio.run(tools.run_tool(ctx, "move_booking", {"booking_id": "b1", "date": day(2), "time": "11:00 AM"}))
    assert out["moved"] and out["status"] == "confirmed" and "11:00 AM Singapore time (" in out["new_time"] and "in London" in out["new_time"]
    assert (repo.bookings[0]["booking_date"], repo.bookings[0]["slot"], repo.bookings[0]["status"]) == (day(2), "11:00 AM", "confirmed")
    assert mails[0]["kind"] == "mira-moved" and "11:00 AM" in mails[0]["html"] and "1:00 AM" in mails[0]["html"]


def test_does_not_move_to_a_closed_or_taken_time_or_somebody_elses_booking(on, orders_repo):
    _, mails = on
    repo = FakeMiraRepo(bookings=[booked(), booked(id="b2", phone="+6590000000")])
    ctx = context(orders_repo, repo)
    orders_repo.blocked[day(2)] = [SLOTS[0]]
    before = [dict(b) for b in repo.bookings]
    closed = next(d for d in (today_sgt() + timedelta(days=k) for k in range(1, 5)) if not is_open_day(d)).isoformat()

    def move(**over):
        return asyncio.run(tools.run_tool(ctx, "move_booking", {"booking_id": "b1", "date": day(2), "time": SLOTS[1], **over}))

    for bad in ({"booking_id": "b2"}, {"time": SLOTS[0]}, {"date": closed}, {"time": "2:00 AM"}, {"date": day(), "time": SLOTS[0]}):
        assert "error" in move(**bad), bad
    repo.clash = True  # someone paid for the time in the same moment
    assert "unchanged" in move()["error"]
    repo.clash, repo.bookings[0]["booking_date"] = False, (today_sgt() - timedelta(days=1)).isoformat()
    assert "already started" in move()["error"]
    repo.bookings[0]["booking_date"] = day()
    assert repo.bookings == before and mails == []


def test_collects_reading_details_step_by_step(orders_repo):
    repo = FakeMiraRepo(bookings=[booked(user_id="u1"), booked(id="b2", phone="+6590000000")])
    ctx = context(orders_repo, repo)

    def save(**args):
        return asyncio.run(tools.run_tool(ctx, "save_reading_details", {"booking_id": "b1", **args}))

    assert asyncio.run(tools.my_booking(ctx))["coming_sessions"][0]["still_needed_for_the_reading"] == ["birth_time", "birth_place"]
    assert save(birth_time="not known")["still_needed_for_the_reading"] == ["birth_place"]
    assert save(birth_place=" Pune,  India ")["still_needed_for_the_reading"] == []
    assert repo.bookings[0]["reading_details"] == {
        "name": "Asha", "birth_date": "1980-02-03", "birth_time": "not known", "birth_place": "Pune, India"}
    for bad in ({"booking_id": "b2", "name": "X"}, {"birth_date": "3 Feb"}, {"birth_date": "2999-01-01"}):
        assert "error" in save(**bad), bad


def test_buyers_birthday_is_not_used_for_somebody_elses_reading(orders_repo):
    repo = FakeMiraRepo(bookings=[booked(user_id="u1")])
    out = asyncio.run(tools.save_reading_details(context(orders_repo, repo), "b1", name="Ravi"))
    assert "birth_date" in out["still_needed_for_the_reading"] and repo.bookings[0]["reading_details"] == {"name": "Ravi"}


class FakeBookingsTable:
    """Just enough of the Supabase query builder for MiraRepo.confirm and .move."""

    def __init__(self, rows):
        self.rows, self.tests, self.new = rows, [], None

    def table(self, name):
        return FakeBookingsTable(self.rows[name] if isinstance(self.rows, dict) else self.rows)

    def select(self, _):
        return self

    def update(self, new):
        self.new = new
        return self

    def eq(self, k, v):
        self.tests.append(lambda r: r[k] == v)
        return self

    def neq(self, k, v):
        self.tests.append(lambda r: r[k] != v)
        return self

    def match(self, want):
        for k, v in want.items():
            self.eq(k, v)
        return self

    def execute(self):
        hit = [r for r in self.rows if all(t(r) for t in self.tests)]
        for r in hit if self.new else ():
            r.update(self.new)
        return type("Result", (), {"data": [dict(r) for r in hit]})


def real_repo(*bookings):
    repo = MiraRepo.__new__(MiraRepo)
    repo._db = FakeBookingsTable({"bookings": list(bookings), "order_items": [{"id": "oi-1", "preferred_date": day(), "preferred_time": SLOTS[0]}]})
    return repo, repo._db.rows


def test_two_people_never_share_a_time():
    mine = booked(order_item_id="oi-1", created_at="2026-12-30T02:00:00Z")
    first = booked(id="b2", created_at="2026-12-30T01:00:00Z")
    repo, db = real_repo(mine, first)
    assert repo.confirm(dict(mine)) is False and mine["status"] == "pending"  # the other one paid first
    assert repo.confirm(dict(first)) is True and first["status"] == "confirmed"
    first.update(booking_date=day(2), slot=SLOTS[3])
    before = dict(mine)
    assert repo.move(dict(mine), day(2), SLOTS[3]) is False and mine == before  # put back
    assert repo.move(dict(mine), day(2), SLOTS[4]) is True
    assert (mine["booking_date"], mine["slot"], mine["status"]) == (day(2), SLOTS[4], "confirmed")
    assert db["order_items"][0]["preferred_time"] == SLOTS[4]
    assert repo.move({**before}, day(3), SLOTS[4]) is False  # stale copy of the booking


# ---- the reminder an hour before -------------------------------------------------------------
@pytest.fixture
def reminding(on, monkeypatch):
    monkeypatch.setattr(settings, "mira_reminder_template", "session_reminder")
    out = []

    async def fake_template(to, name, values, key, language="en"):
        out.append((to, name, values, key))

    monkeypatch.setattr(reminders, "send_template", fake_template)
    return out


def before(slot, minutes, n=1):
    return slot_start(date.fromisoformat(day(n)), slot) - timedelta(minutes=minutes)


def remind(repo, now):
    return asyncio.run(reminders.send_due(repo, now))["sent"]


def test_reminds_once_an_hour_before_on_both_clocks(reminding):
    repo = FakeMiraRepo(bookings=[booked(reminder_ticked=True)])  # 1:00 AM: the reminder goes out just after midnight
    assert remind(repo, before("1:00 AM", 65)) == 0
    assert [remind(repo, before("1:00 AM", m)) for m in (58, 53, 48)] == [1, 0, 0]
    to, name, values, _ = reminding[0]
    assert (to, name, values[:2]) == (PHONE, "session_reminder", ["Asha", "Numerology Session"])
    assert "1:00 AM Singapore time (" in values[2] and "in London" in values[2]
    assert "reply YES" in repo.rows[-1]["content"]["text"] and "{{" not in repo.rows[-1]["content"]["text"]


def test_reminder_follows_a_moved_session(reminding):
    repo = FakeMiraRepo(bookings=[booked(reminder_ticked=True)])
    assert remind(repo, before("1:00 AM", 55)) == 1
    repo.move(repo.bookings[0], day(), "3:00 PM")
    assert remind(repo, before("1:00 AM", 50)) == 0 and remind(repo, before("3:00 PM", 60)) == 1
    assert "3:00 PM" in reminding[-1][2][2]


@pytest.mark.parametrize("row", [
    {}, {"reminder_ticked": True, "whatsapp_ok": False}, {"reminder_ticked": True, "status": "cancelled"},
    {"reminder_ticked": True, "phone": ""}, {"reminder_ticked": True, "phone": "07700 900123"}, {"reminder_ticked": True, "slot": "noon"}])
def test_no_reminder_without_agreement_or_for_a_cancelled_session(reminding, row):
    assert remind(FakeMiraRepo(bookings=[booked(**row)]), before("1:00 AM", 55)) == 0 and reminding == []


def test_no_reminder_too_late_or_while_off_or_for_the_second_payer(reminding, monkeypatch):
    repo = FakeMiraRepo(bookings=[booked(reminder_ticked=True)])
    assert remind(repo, before("1:00 AM", 5)) == 0
    repo.clash = True
    assert remind(repo, before("1:00 AM", 55)) == 0
    repo.clash = False
    monkeypatch.setattr(settings, "mira_reminder_template", "")
    assert remind(repo, before("1:00 AM", 55)) == 0 and reminding == []


def test_failed_reminder_is_tried_again(reminding, monkeypatch):
    repo = FakeMiraRepo(bookings=[booked(whatsapp_ok=True)])
    works = reminders.send_template

    async def broken(*a, **kw):
        raise telnyx.SendError("Telnyx returned 500")

    monkeypatch.setattr(reminders, "send_template", broken)
    assert remind(repo, before("1:00 AM", 58)) == 0
    monkeypatch.setattr(reminders, "send_template", works)
    assert remind(repo, before("1:00 AM", 53)) == 1


def test_reminder_choice_and_yes_are_saved_for_own_booking_only(reminding, orders_repo):
    repo = FakeMiraRepo(bookings=[booked(), booked(id="b2", phone="+6590000000")])
    ctx = context(orders_repo, repo)
    assert asyncio.run(tools.my_booking(ctx))["coming_sessions"][0]["whatsapp_reminder"] == "not asked yet"
    asyncio.run(tools.set_reminder(ctx, "b1", True))
    assert asyncio.run(tools.my_booking(ctx))["coming_sessions"][0]["whatsapp_reminder"] == "on"
    asyncio.run(tools.confirm_coming(ctx, "b1"))
    assert repo.bookings[0]["coming_for"] == f"{day()} 1:00 AM"
    assert "error" in asyncio.run(tools.set_reminder(ctx, "b2", True)) and "error" in asyncio.run(tools.confirm_coming(ctx, "b2"))
    assert "whatsapp_ok" not in repo.bookings[1] and "coming_for" not in repo.bookings[1]


def test_real_claim_is_won_once_and_only_for_an_unchanged_booking():
    row = booked(reminded_for="")
    repo, _ = real_repo(row)
    seen = dict(row)
    assert [repo.claim_reminder(seen), repo.claim_reminder(seen)] == [True, False]
    row.update(slot="3:00 PM")
    assert repo.claim_reminder(seen) is False
    row.update(status="cancelled")
    assert repo.claim_reminder(dict(row)) is False


def test_reminder_job_needs_the_secret(monkeypatch):
    reset_all()
    monkeypatch.setattr(settings, "jobs_secret", "s3")
    app.dependency_overrides[get_mira_repo] = lambda: FakeMiraRepo()
    try:
        client = TestClient(app)
        assert client.post("/jobs/reminders").status_code == 403
        assert client.post("/jobs/reminders", headers={"X-Jobs-Secret": "s3"}).json() == {"sent": 0, "failed": 0}
    finally:
        app.dependency_overrides.pop(get_mira_repo, None)


def test_template_message_names_the_messaging_profile(monkeypatch):
    seen = {}

    class Client:
        def __init__(self, **kw): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *a): ...

        async def post(self, url, json, headers):
            seen.update(json=json, headers=headers)
            return type("R", (), {"status_code": 200})

    monkeypatch.setattr(telnyx.httpx, "AsyncClient", Client)
    monkeypatch.setattr(settings, "telnyx_messaging_profile_id", "prof-1")
    asyncio.run(telnyx.send_template(PHONE, "session_reminder", ["Asha", "Session", "Tue"], key="b1-x"))
    sent = seen["json"]
    assert sent["messaging_profile_id"] == "prof-1" and seen["headers"]["Idempotency-Key"] == "b1-x"
    assert [p["text"] for p in sent["whatsapp_message"]["template"]["components"][0]["parameters"]] == ["Asha", "Session", "Tue"]


def test_unknown_tool_and_bad_arguments_do_not_crash(orders_repo):
    ctx = context(orders_repo)
    for name, args in (("nope", {}), ("open_times", {"wrong": 1}), ("open_times", {"timezone": "Asia/Tokyo", "date": "tomorrow"})):
        assert "error" in asyncio.run(tools.run_tool(ctx, name, args))


# ---- payment link webhook ---------------------------------------------------------------------
def test_payment_link_paid_fulfils_and_confirms_on_whatsapp(on, monkeypatch, orders_repo):
    sent, _ = on
    monkeypatch.setattr(settings, "razorpay_webhook_secret", WEBHOOK_SECRET)
    mails = []

    async def fake_mail(**kw):
        mails.append(kw)

    monkeypatch.setattr(orders_service, "send_email", fake_mail)
    monkeypatch.setattr(service, "get_mira_repo", lambda: FakeMiraRepo())
    pay(context(orders_repo), time=SLOTS[2])
    order = orders_repo.orders[0]
    payload = {"event": "payment_link.paid", "payload": {
        "payment_link": {"entity": {"id": "plink_1", "reference_id": order["id"], "status": "paid"}},
        "payment": {"entity": {"id": "pay_9", "order_id": "order_rzpL", "amount": 9600, "currency": "SGD"}}}}
    raw = json.dumps(payload).encode()
    sig = hmac.new(WEBHOOK_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    app.dependency_overrides[get_catalog_repo] = lambda: FakeCatalog()
    try:
        client = TestClient(app)
        for _ in range(2):  # Razorpay retries: only one email and one WhatsApp confirmation
            r = client.post("/webhooks/razorpay", content=raw, headers={"X-Razorpay-Signature": sig, "Content-Type": "application/json"})
            assert r.json() == {"status": "ok"}
    finally:
        app.dependency_overrides.pop(get_catalog_repo, None)
    assert order["status"] == "paid" and len(orders_repo.bookings) == 1 and len(mails) == 1
    assert len(sent) == 1 and sent[0][0] == PHONE and "payment is received" in sent[0][1] and "time is confirmed" in sent[0][1]
    assert "Singapore time (" in sent[0][1] and "in London)" in sent[0][1]
    assert "Ask Mira" in mails[0]["html"] and "in London" in mails[0]["html"]
