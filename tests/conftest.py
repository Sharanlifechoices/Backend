"""Shared fakes. FakeOrdersRepo is installed for every test so nothing ever reaches a real Supabase."""

from __future__ import annotations

import pytest

from app.main import app
from app.modules.downloads.translations import TranslationError, TranslationStore, get_translations
from app.modules.orders.repo import get_orders_repo


class FakeOrdersRepo:
    def __init__(self) -> None:
        self.orders: list[dict] = []
        self.order_items: list[dict] = []
        self.bookings: dict[str, dict] = {}
        self.removed_cart_lines: list[dict] = []
        self.blocked: dict[str, list[str]] = {}
        self.linked: list[tuple[str, str]] = []
        self.n = 0

    def create(self, order, items):
        self.n += 1
        row = {**order, "id": f"order-{self.n}", "status": "created", "razorpay_order_id": None, "razorpay_payment_id": None,
               "paid_at": None, "confirmation_emailed_at": None, "created_at": "2026-01-01T00:00:00Z"}
        self.orders.append(row)
        rows = [{**i, "id": f"oi-{self.n}-{k}", "order_id": row["id"]} for k, i in enumerate(items)]
        self.order_items.extend(rows)
        return {**row, "items": rows}

    def _order(self, **match):
        return next((o for o in self.orders if all(o.get(k) == v for k, v in match.items())), None)

    def by_id(self, order_id):
        o = self._order(id=order_id)
        return dict(o) if o else None

    def attach_payment_link(self, order_id, link_id):
        self._order(id=order_id)["razorpay_payment_link_id"] = link_id

    def attach_razorpay_order(self, order_id, rzp_id):
        self._order(id=order_id)["razorpay_order_id"] = rzp_id

    def mark_failed(self, order_id):
        o = self._order(id=order_id)
        if o["status"] == "created":
            o["status"] = "failed"

    def items(self, order_id):
        return [i for i in self.order_items if i["order_id"] == order_id]

    def item_for_download(self, order_item_id):
        line = next((i for i in self.order_items if i["id"] == order_item_id), None)
        if line is None:
            return None
        return {"id": line["id"], "item_id": line["item_id"], "type": line["type"], "order_status": self._order(id=line["order_id"])["status"]}

    def by_razorpay_id(self, rzp_id):
        o = self._order(razorpay_order_id=rzp_id)
        return dict(o) if o else None

    def for_user(self, user_id, limit=100):
        return [{**o, "order_items": self.items(o["id"])} for o in self.orders if o["user_id"] == user_id and o["status"] == "paid"]

    def owned_item_ids(self, user_id):
        return [i["item_id"] for o in self.orders if o["user_id"] == user_id and o["status"] == "paid" for i in self.items(o["id"]) if i["type"] in ("book", "course")]

    def mark_paid(self, rzp_id, payment_id):
        o = self._order(razorpay_order_id=rzp_id)
        if not o or o["status"] == "paid":
            return None
        o.update(status="paid", razorpay_payment_id=payment_id, paid_at="2026-01-01T00:05:00Z")
        return dict(o)

    def ensure_bookings(self, order, items):
        made = [i for i in items if i["type"] == "service"]
        for i in made:
            self.bookings.setdefault(i["id"], {"date": i["preferred_date"], "slot": i["preferred_time"], "service": i["item_id"], "status": "pending"})
        return len(made)

    def remove_cart_lines(self, user_id, items):
        self.removed_cart_lines.extend(items)

    def claim_confirmation_email(self, order_id):
        o = self._order(id=order_id)
        if o["confirmation_emailed_at"]:
            return False
        o["confirmation_emailed_at"] = "now"
        return True

    def release_confirmation_email(self, order_id):
        self._order(id=order_id)["confirmation_emailed_at"] = None

    def link_guest_orders(self, user_id, email):
        self.linked.append((user_id, email))
        mine = [o for o in self.orders if o.get("user_id") is None and o.get("email", "").lower() == email.lower()]
        for o in mine:
            o["user_id"] = user_id
        return len(mine)

    def unavailable_slots(self, day):
        return sorted(self.blocked.get(day, []))


@pytest.fixture(autouse=True)
def orders_repo():
    repo = FakeOrdersRepo()
    app.dependency_overrides[get_orders_repo] = lambda: repo
    yield repo
    app.dependency_overrides.pop(get_orders_repo, None)


class FakeTranslations(TranslationStore):
    """The real store over an in-memory bucket. `bucket` maps a file name to its size."""

    def __init__(self) -> None:
        super().__init__()
        self.bucket: dict[str, int] = {}
        self.calls: list[tuple] = []
        self.down, self.public = False, False

    def put(self, name, size=1000):
        self.bucket[name] = size
        self._next_look = 0.0

    def _call(self, method, path, body=None):
        self.calls.append((method, path, body))
        if self.down:
            raise TranslationError("HTTP 500")
        if path.startswith("/bucket/"):
            return {"id": "products", "public": self.public}
        if path.startswith("/object/list/"):
            return [{"name": n, "metadata": {"size": s}} for n, s in sorted(self.bucket.items())][body["offset"]:][: body["limit"]]
        if path.startswith("/object/upload/sign/"):
            return {"url": path + "?token=t"}
        if path == "/object/move":
            del self.bucket[body["sourceKey"].rsplit("/", 1)[-1]]
            return {}
        raise AssertionError(path)


@pytest.fixture(autouse=True)
def translations():
    store = FakeTranslations()
    app.dependency_overrides[get_translations] = lambda: store
    yield store
    app.dependency_overrides.pop(get_translations, None)


class FakeTeamStore:
    """Admin roles keyed by user id; `accounts` maps email -> user id (the profiles lookup)."""

    def __init__(self) -> None:
        self.roles: dict[str, dict] = {}
        self.accounts: dict[str, str] = {}

    def _email(self, user_id):
        return next((e for e, u in self.accounts.items() if u == user_id), f"{user_id}@x.com")

    def member(self, user_id):
        from app.modules.admin.team import member_from
        return member_from(user_id, self._email(user_id), {"lc_admin": self.roles.get(user_id)})

    def members(self):
        return [m for m in (self.member(u) for u in list(self.roles)) if m]

    def user_id_for_email(self, email):
        return self.accounts.get(email.lower())

    def save(self, user_id, info):
        if info is None:
            self.roles.pop(user_id, None)
        else:
            self.roles[user_id] = dict(info)


@pytest.fixture(autouse=True)
def team():
    from app.modules.admin.team import Team, get_team
    t = Team(FakeTeamStore())
    app.dependency_overrides[get_team] = lambda: t
    yield t
    app.dependency_overrides.pop(get_team, None)


class FakePeopleRepo:
    """The four record lists the People tab joins, plus bookings and emails for one person's card."""

    def __init__(self) -> None:
        self.rows: dict[str, list[dict]] = {k: [] for k in ("profiles", "leads", "enquiries", "orders")}
        self.extra: dict[str, list[dict]] = {"bookings": [], "emails": []}

    def everyone(self):
        return self.rows

    def person(self, key):
        from app.modules.people.service import person_key
        return {**{k: [r for r in v if person_key(k, r) == key] for k, v in self.rows.items()}, **self.extra}

    def numbers_for(self, emails):
        from app.core.dates import karmic
        from app.modules.people.service import dobs_by_email
        return {e: karmic(d[0]) for e, d in dobs_by_email(self.rows["profiles"], self.rows["leads"]).items() if e in emails}


@pytest.fixture(autouse=True)
def people_repo():
    from app.modules.people.repo import get_people_repo
    repo = FakePeopleRepo()
    app.dependency_overrides[get_people_repo] = lambda: repo
    yield repo
    app.dependency_overrides.pop(get_people_repo, None)
