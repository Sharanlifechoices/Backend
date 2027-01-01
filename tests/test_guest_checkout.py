"""Buying with just an email. Uses the fakes and helpers of test_orders."""
import json

import pytest

from app.core.config import settings
from app.core.scheduling import SLOTS
from app.main import app
from app.modules.auth.dependencies import CurrentUser, get_current_user
from app.modules.orders.repo import OrdersRepo
from tests.test_orders import ctx, future, hook, pay_sig, start, verify  # noqa: F401  (ctx is a fixture)

BOOK = {"item_id": "book-1"}


@pytest.fixture
def guest(ctx):  # noqa: F811
    app.dependency_overrides.pop(get_current_user)  # nobody is signed in
    return ctx


def session_line(slot=SLOTS[1]):
    return {"item_id": "svc-n", "preferred_date": future(), "preferred_time": slot}


def buy(client, items=(BOOK,), **extra):
    return client.post("/checkout/guest", json={"email": "New.Buyer@Example.com", "items": list(items), **extra})


def settle(client, body, payment_id="pay_1", signature=None):
    return client.post("/checkout/guest/verify", json={
        "razorpay_order_id": body["razorpay_order_id"], "razorpay_payment_id": payment_id,
        "razorpay_signature": signature or pay_sig(body["razorpay_order_id"], payment_id),
    })


def test_guest_buys_a_book_with_only_an_email(guest):
    r = buy(guest)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["amount"] == 2775 and body["prefill"] == {"name": "", "email": "new.buyer@example.com", "contact": ""}
    order = guest.repo.orders[0]
    assert order["user_id"] is None and order["email"] == "new.buyer@example.com" and order["source"] == "cart"
    paid = settle(guest, body)
    assert paid.status_code == 200 and paid.json()["status"] == "paid"
    assert "/downloads/" in paid.json()["items"][0]["pdf_url"] and "secret" not in paid.text
    assert paid.json()["confirmation_email"]["sent_to"] == "new.buyer@example.com"
    assert len(guest.sent) == 1 and guest.sent[0]["to"] == "new.buyer@example.com"
    assert guest.repo.removed_cart_lines == []


def test_guest_price_comes_from_the_catalog(guest):
    r = buy(guest, [{**BOOK, "price_minor": 1}], amount=1, total_minor=1, user_id="user-1")
    assert r.json()["amount"] == 2775 and guest.repo.orders[0]["user_id"] is None


def test_repeated_lines_are_charged_once(guest):
    assert buy(guest, [BOOK, BOOK, session_line(), session_line()], full_name="Asha").json()["amount"] == 2775 + 9600


@pytest.mark.parametrize("items", [[], [{"item_id": "nope"}], [{"item_id": "retreat"}], [{"item_id": "svc-n"}], [{**BOOK, "preferred_time": SLOTS[0]}]])
def test_unbuyable_guest_carts_are_refused(guest, items):
    assert buy(guest, items, full_name="Asha Rao").status_code == 400
    assert guest.repo.orders == [] and guest.razorpay.calls == []


@pytest.mark.parametrize("bad", [{"email": "not-an-email"}, {"email": ""}, {"phone": "abc"}, {"items": [BOOK] * 31}, {"full_name": "x" * 81}])
def test_bad_guest_details_are_refused(guest, bad):
    assert buy(guest, **{"items": [BOOK], **bad} if "items" not in bad else bad).status_code == 422
    assert guest.repo.orders == []


def test_guest_session_needs_a_name_and_a_free_slot(guest):
    assert buy(guest, [session_line()]).status_code == 400
    body = buy(guest, [session_line()], full_name=" Asha  Rao ", phone="+65 8000 0000").json()
    assert settle(guest, body).status_code == 200 and len(guest.repo.bookings) == 1
    assert guest.repo.orders[0]["customer_name"] == "Asha Rao" and guest.repo.orders[0]["phone"] == "+65 8000 0000"
    guest.repo.blocked[future()] = [SLOTS[1]]
    assert buy(guest, [session_line()], full_name="Asha Rao").status_code == 409


def test_guest_time_zone_is_kept_for_sessions_only(guest):
    buy(guest, [session_line()], full_name="Asha Rao", timezone="Europe/London")
    assert guest.repo.orders[0]["attribution"]["timezone"] == "Europe/London"
    buy(guest, timezone="Europe/London")
    assert "timezone" not in guest.repo.orders[1].get("attribution", {})
    assert buy(guest, [session_line()], full_name="Asha Rao", timezone="nonsense").status_code == 200


def test_guest_order_is_answered_in_the_page_language(guest):
    paid = settle(guest, buy(guest, lang="es").json()).json()
    assert guest.repo.orders[0]["attribution"]["lang"] == "es"
    assert paid["confirmation_email"]["search_for"] in guest.sent[0]["subject"]
    assert "crea una cuenta con este mismo correo" in guest.sent[0]["html"]


def test_expired_link_page_is_translated_word_for_word():
    from app.core.translations import TEXTS
    from app.modules.downloads import router as downloads
    assert all(text in TEXTS for page in (downloads._EXPIRED, downloads._INVALID) for text in page)


def test_forged_guest_signature_delivers_nothing(guest):
    body = buy(guest).json()
    assert settle(guest, body, signature="0" * 64).status_code == 400
    assert settle(guest, body, signature=pay_sig(body["razorpay_order_id"], "pay_1", "other")).status_code == 400
    # a real signature cannot be moved to another order
    other = buy(guest).json()
    assert settle(guest, other, signature=pay_sig(body["razorpay_order_id"], "pay_1")).status_code == 400
    assert guest.sent == [] and all(o["status"] == "created" for o in guest.repo.orders)


def test_replays_and_the_webhook_send_one_email(guest):
    body = buy(guest, [BOOK, session_line()], full_name="Asha").json()
    assert hook(guest, body).json() == {"status": "ok"}  # the buyer closed the tab
    assert settle(guest, body).status_code == 200 and settle(guest, body).status_code == 200
    hook(guest, body)
    assert len(guest.sent) == 1 and len(guest.repo.bookings) == 1


def test_guest_and_account_orders_cannot_be_settled_through_the_other_door(ctx):  # noqa: F811
    account_order = start(ctx)
    assert settle(ctx, account_order).status_code == 404
    guest_order = buy(ctx).json()
    assert verify(ctx, guest_order).status_code == 404
    assert all(o["status"] == "created" for o in ctx.repo.orders)


def test_guest_order_joins_the_account_once_the_email_is_proven(guest):
    settle(guest, buy(guest).json())
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id="user-9", email="new.buyer@example.com", access_token="t")
    assert guest.get("/orders").json()["orders"] == []
    assert guest.repo.link_guest_orders("user-9", "new.buyer@example.com") == 1
    assert len(guest.get("/orders").json()["orders"]) == 1


def test_razorpay_outage_and_rate_limit(guest):
    guest.razorpay.fail = True
    assert buy(guest).status_code == 502 and guest.repo.orders[0]["status"] == "failed"
    codes = [buy(guest).status_code for _ in range(20)]
    assert codes[-1] == 429


def test_guest_answer_never_carries_secrets(guest):
    text = json.dumps(buy(guest).json())
    assert settings.razorpay_key_secret not in text and "account" not in text


class _Query:
    def __init__(self, log, table):
        self.log, self.table = log, table

    def update(self, values):
        return self

    def is_(self, *args):
        return self

    def ilike(self, column, pattern):
        self.log.append((self.table, pattern))
        return self

    def execute(self):
        return type("R", (), {"data": [{"id": "o1"}]})()


def test_linking_matches_the_exact_address_and_moves_bookings_too():
    seen = []
    repo = OrdersRepo.__new__(OrdersRepo)
    repo._db = type("Db", (), {"table": lambda self, name: _Query(seen, name)})()
    assert repo.link_guest_orders("user-1", "a_b%*c@x.com") == 1
    assert seen == [("orders", r"a\_b\%\*c@x.com"), ("bookings", r"a\_b\%\*c@x.com")]


def test_guest_can_ask_for_the_whatsapp_reminder(guest):
    assert buy(guest, [session_line()], full_name="Asha", reminder_phone="9123 4567").status_code == 200
    order = guest.repo.orders[-1]
    assert order["phone"] == "+6591234567" and order["attribution"]["whatsapp_reminder"] == "yes"
    assert buy(guest, [BOOK], reminder_phone="9123 4567").status_code == 200  # no session: the number is not kept
    assert not guest.repo.orders[-1]["phone"]
