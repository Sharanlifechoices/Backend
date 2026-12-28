"""Mira on WhatsApp: when she speaks, what her tools do, and the payment-link webhook."""

import asyncio
import hashlib
import hmac
import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.scheduling import SLOTS, today_sgt
from app.main import app
from app.modules.catalog.repo import get_catalog_repo
from app.modules.mira import brain, service, tools
from app.modules.mira.tools import Context
from app.modules.orders import service as orders_service
from app.modules.whatsapp.service import customer_text
from tests.test_orders import CATALOG, WEBHOOK_SECRET, FakeCatalog

PHONE = "+6591234567"


def day(n=3):
    return (today_sgt() + timedelta(days=n)).isoformat()


class FakeMiraRepo:
    def __init__(self, sharan=False, handover=False):
        self.rows, self.sharan, self.handover = [], sharan, handover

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


class FakeStore:
    def __init__(self):
        self.rows = []

    def create(self, row):
        self.rows.append(row)
        return {**row, "id": f"id-{len(self.rows)}"}

    def mark(self, *a):
        pass


@pytest.fixture
def on(monkeypatch):
    for k, v in (("mira_whatsapp", "on"), ("telnyx_api_key", "t"), ("anthropic_api_key", "a"),
                 ("whatsapp_business_number", "+6589220656"), ("retreat_notify_emails", "team@x.com")):
        monkeypatch.setattr(settings, k, v)
    sent, mails = [], []

    async def fake_send(to, text):
        sent.append((to, text))

    async def fake_mail(**kw):
        mails.append(kw)

    monkeypatch.setattr(service, "send_text", fake_send)
    monkeypatch.setattr(tools, "send_email", fake_mail)
    return sent, mails


def context(orders_repo):
    return Context(phone=PHONE, contact="c1", catalog=FakeCatalog(), orders=orders_repo, razorpay=FakeLinks(),
                   leads=FakeStore(), enquiries=FakeStore())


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
    assert asyncio.run(service.handle_message(PHONE, "hello", FakeMiraRepo(), context(orders_repo))) is None


def test_quiet_while_sharan_is_chatting_or_after_handover(on, monkeypatch, orders_repo):
    sent, _ = on
    model_says(monkeypatch, "hi")
    for repo in (FakeMiraRepo(sharan=True), FakeMiraRepo(handover=True)):
        assert asyncio.run(service.handle_message(PHONE, "hello", repo, context(orders_repo))) is None
    assert asyncio.run(service.handle_message("+65 8922 0656", "note to self", FakeMiraRepo(), context(orders_repo))) is None
    assert sent == []


def test_replies_and_remembers(on, monkeypatch, orders_repo):
    sent, _ = on
    seen = model_says(monkeypatch, "Namaste! I'm Mira.", "Of course.")
    repo = FakeMiraRepo()
    asyncio.run(service.handle_message(PHONE, "hello", repo, context(orders_repo)))
    asyncio.run(service.handle_message(PHONE, "can you help?", repo, context(orders_repo)))
    assert sent == [(PHONE, "Namaste! I'm Mira."), (PHONE, "Of course.")]
    assert [m["role"] for m in seen[1]] == ["user", "assistant", "user"]


def test_model_failure_sends_a_kind_fallback(on, monkeypatch, orders_repo):
    sent, _ = on

    async def boom(messages):
        raise brain.BrainError("down")

    monkeypatch.setattr(brain, "_call", boom)
    asyncio.run(service.handle_message(PHONE, "hello", FakeMiraRepo(), context(orders_repo)))
    assert sent and sent[0][1] == brain.FALLBACK


# ---- tools ----------------------------------------------------------------------------------
def test_books_a_session_with_a_payment_link(on, monkeypatch, orders_repo):
    sent, _ = on
    ctx = context(orders_repo)
    model_says(monkeypatch, [("check_availability", {"date": day()})],
               [("create_payment", {"items": [{"item_id": "svc-n", "date": day(), "time": SLOTS[1]}],
                                    "name": "Asha", "email": "ASHA@x.com"})],
               "Here is your link: https://rzp.io/rzp/abc")
    asyncio.run(service.handle_message(PHONE, "book me", FakeMiraRepo(), ctx))
    order = orders_repo.orders[0]
    assert order["source"] == "whatsapp" and order["phone"] == PHONE and order["email"] == "asha@x.com"
    assert order["total_minor"] == 9600 and order["channel"] == "whatsapp" and order["razorpay_payment_link_id"] == "plink_1"
    assert ctx.razorpay.calls[0]["reference_id"] == order["id"] and sent[0][1].endswith("abc")


def test_payment_refuses_taken_slots_bad_items_and_missing_email(orders_repo):
    ctx = context(orders_repo)
    orders_repo.blocked[day()] = [SLOTS[0]]
    run = lambda **kw: asyncio.run(tools.create_payment(ctx, **kw))
    assert "taken" in run(items=[{"item_id": "svc-n", "date": day(), "time": SLOTS[0]}], name="A", email="a@x.com")["error"]
    assert "error" in run(items=[{"item_id": "retreat"}], name="A", email="a@x.com")
    assert "error" in run(items=[{"item_id": "book-1"}], name="A", email="nope")
    assert "error" in run(items=[{"item_id": "svc-n", "date": day(60), "time": SLOTS[0]}], name="A", email="a@x.com")
    assert orders_repo.orders == []


def test_book_sale(orders_repo):
    ctx = context(orders_repo)
    out = asyncio.run(tools.create_payment(ctx, items=[{"item_id": "book-1"}, {"item_id": "book-2"}], name="A", email="a@x.com"))
    assert out["payment_link"] == "https://rzp.io/rzp/abc" and orders_repo.orders[0]["total_minor"] == 5550


def test_retreat_enquiry_goes_to_the_team(on, monkeypatch, orders_repo):
    _, mails = on
    from app.modules.enquiries import router as enq
    monkeypatch.setattr(enq, "send_email", lambda **kw: _record(mails, kw))
    ctx = context(orders_repo)
    out = asyncio.run(tools.save_retreat_enquiry(ctx, name="Li", message="10-day retreat in March", email="li@x.com", guests=2, room="twin"))
    row = ctx.enquiries.rows[0]
    assert out["saved"] and row["source"] == "mira" and row["phone"] == PHONE and row["channel"] == "whatsapp"
    assert {m["kind"] for m in mails} == {"retreat-ack", "retreat-notify"}


async def _record(mails, kw):
    mails.append(kw)


def test_lead_and_handover(on, monkeypatch, orders_repo):
    sent, mails = on
    ctx = context(orders_repo)
    asyncio.run(tools.save_lead(ctx, name="Ken", note="wants a business reading"))
    assert ctx.leads.rows[0]["form"] == "whatsapp_mira" and ctx.leads.rows[0]["phone"] == PHONE
    model_says(monkeypatch, [("handover_to_sharan", {"reason": "asked for SharanJi"})], "SharanJi will reply soon.")
    repo = FakeMiraRepo()
    asyncio.run(service.handle_message(PHONE, "I want to speak to Sharan", repo, ctx))
    assert repo.rows[-1]["content"]["handover"] is True and mails[-1]["kind"] == "mira-handover"


def test_unknown_tool_and_bad_arguments_do_not_crash(orders_repo):
    ctx = context(orders_repo)
    assert "error" in asyncio.run(tools.run_tool(ctx, "nope", {}))
    assert "error" in asyncio.run(tools.run_tool(ctx, "check_availability", {"wrong": 1}))
    assert "error" in asyncio.run(tools.run_tool(ctx, "check_availability", {"date": "tomorrow"}))


# ---- payment link webhook ---------------------------------------------------------------------
def test_payment_link_paid_fulfils_and_confirms_on_whatsapp(on, monkeypatch, orders_repo):
    sent, _ = on
    monkeypatch.setattr(settings, "razorpay_webhook_secret", WEBHOOK_SECRET)
    mails = []

    async def fake_mail(**kw):
        mails.append(kw)

    monkeypatch.setattr(orders_service, "send_email", fake_mail)
    monkeypatch.setattr(service, "get_mira_repo", lambda: FakeMiraRepo())
    asyncio.run(tools.create_payment(context(orders_repo), items=[{"item_id": "svc-n", "date": day(), "time": SLOTS[2]}],
                                     name="Asha", email="a@x.com"))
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
    assert len(sent) == 1 and sent[0][0] == PHONE and "payment is received" in sent[0][1]
