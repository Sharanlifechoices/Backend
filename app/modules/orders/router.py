"""Checkout, payment verification, Razorpay webhook, order history and slot availability.

Prices always come from the catalog; nothing the client sends about amounts is trusted.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.attribution import Attribution, attribution_fields
from app.core.config import settings
from app.core.email_templates import subject_search
from app.core.languages import WithLang, remember_lang, stored_lang
from app.core.logging_setup import log_event
from app.core.rate_limit import rate_limit
from app.core.scheduling import BOOKING_WINDOW_DAYS, SLOTS, closed_slots, known_timezone, today_sgt
from app.modules.auth.backend import AuthBackend, get_backend
from app.modules.auth.dependencies import CurrentUser, get_current_user
from app.modules.auth.schemas import clean_phone
from app.modules.cart.repo import CartRepo, get_cart_repo
from app.modules.cart.router import warm_catalog
from app.modules.cart.rules import check_line
from app.modules.catalog.repo import CatalogRepo
from app.modules.catalog.types import is_deliverable
from app.modules.downloads.links import PAGE_LINK_SECONDS, download_link
from app.modules.mira.access import e164
from app.modules.orders import razorpay as rzp
from app.modules.orders.razorpay import RazorpayClient, RazorpayError, get_razorpay
from app.modules.orders.repo import OrdersRepo, get_orders_repo
from app.modules.orders.service import fulfil_paid_order, receipt_number

_log = logging.getLogger(__name__)
router = APIRouter(tags=["orders"])

_WEBHOOK_EVENTS = {"payment.captured", "order.paid"}


class CheckoutMeta(WithLang):  # `lang`: the order email, receipt and later follow-up are written in it
    attribution: Optional[Attribution] = None  # where the buyer first came from (no personal details)
    timezone: str = ""  # the buyer's own time zone, so messages can show a session in both times

    reminder_phone: str = ""  # WhatsApp number, sent only when the buyer ticked "remind me one hour before"

    @field_validator("reminder_phone", mode="before")
    @classmethod
    def _real_phone(cls, v):
        return e164(str(v or "")[:40])  # an odd value must never stop a payment

    @field_validator("timezone", mode="before")
    @classmethod
    def _real_timezone(cls, v):
        return known_timezone(v)  # an odd value must never stop a payment


class SessionCheckout(CheckoutMeta):
    item_id: str = Field(min_length=1, max_length=64)
    preferred_date: date
    preferred_time: str = Field(max_length=16)


class GuestLine(BaseModel):
    item_id: str = Field(min_length=1, max_length=64)
    preferred_date: Optional[date] = None
    preferred_time: Optional[str] = Field(default=None, max_length=16)


class GuestCheckout(CheckoutMeta):
    """Buying without an account: the browser sends which items it wants, never what they cost."""

    email: EmailStr
    full_name: str = Field(default="", max_length=80)
    phone: str = Field(default="", max_length=30)
    items: list[GuestLine] = Field(max_length=30)

    _v_phone = field_validator("phone")(clean_phone)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()

    @field_validator("full_name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        return " ".join(v.split())


@dataclass
class Buyer:
    email: str
    name: str = ""
    phone: str = ""
    user_id: Optional[str] = None  # None = guest; the order joins their account when they prove the email is theirs


class VerifyRequest(BaseModel):
    razorpay_order_id: str = Field(min_length=1, max_length=64)
    razorpay_payment_id: str = Field(min_length=1, max_length=64)
    razorpay_signature: str = Field(min_length=1, max_length=256)


def _order_item(line: dict, item: dict) -> dict:
    return {
        "item_id": item["id"], "type": item["type"], "title": item["title"], "subtitle": item.get("subtitle", ""),
        "price_minor": item["price_minor"], "currency": item["currency"],
        "preferred_date": line["preferred_date"].isoformat() if isinstance(line["preferred_date"], date) else line["preferred_date"],
        "preferred_time": line["preferred_time"],
    }


async def _account_buyer(user: CurrentUser, backend: AuthBackend) -> Buyer:
    profile = await run_in_threadpool(backend.profile_by_id, user.id) or {}
    email = user.email or profile.get("email")
    if not email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Your account has no email address")
    return Buyer(email=email, name=profile.get("full_name", ""), phone=profile.get("phone", ""), user_id=user.id)


async def _start_checkout(
    buyer: Buyer, lines: list[dict], source: str, catalog: CatalogRepo,
    repo: OrdersRepo, razorpay: RazorpayClient, attribution: Optional[Attribution] = None,
    timezone: str = "", lang: str = "en", reminder_phone: str = "",
) -> dict:
    if not lines:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Your cart is empty")
    items: list[dict] = []
    for line in lines:
        item = catalog.get(line["item_id"])
        pdate = date.fromisoformat(str(line["preferred_date"])) if line.get("preferred_date") else None
        try:
            check_line(item, pdate, line.get("preferred_time"))
        except ValueError as exc:
            title = item["title"] if item else line["item_id"]
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"{title}: {exc}")
        items.append(_order_item({**line, "preferred_date": pdate}, item))
    if len({i["currency"] for i in items}) != 1:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Items in different currencies cannot be paid together")

    for day in {i["preferred_date"] for i in items if i["preferred_date"]}:
        unavailable = {*await run_in_threadpool(repo.unavailable_slots, day), *closed_slots(date.fromisoformat(str(day)))}
        if any(i["preferred_time"] in unavailable for i in items if i["preferred_date"] == day):
            raise HTTPException(status.HTTP_409_CONFLICT, detail=f"That time on {day} is no longer available. Please pick another.")

    total, currency = sum(i["price_minor"] for i in items), items[0]["currency"]

    origin = remember_lang(attribution_fields(attribution), lang)
    if timezone and any(i["preferred_date"] for i in items):
        origin["attribution"] = {**origin.get("attribution", {}), "timezone": timezone}  # kept in this JSON column: no migration

    if reminder_phone and any(i["preferred_date"] for i in items):
        origin["attribution"] = {**origin.get("attribution", {}), "whatsapp_reminder": "yes"}
    else:
        reminder_phone = ""

    order = await run_in_threadpool(
        repo.create,
        {
            "user_id": buyer.user_id, "email": buyer.email, "customer_name": buyer.name, "phone": reminder_phone or buyer.phone,
            "source": source, "total_minor": total, "currency": currency, **origin,
        },
        items,
    )
    try:
        remote = await razorpay.create_order(total, currency, order["id"], {"order_id": order["id"], "user_id": buyer.user_id or "guest"})
    except RazorpayError as exc:
        await run_in_threadpool(repo.mark_failed, order["id"])
        log_event(_log, "razorpay order creation failed", {"order_id": order["id"], "error": str(exc)}, level=logging.ERROR)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail="Payments are unavailable right now. Please try again shortly.")
    await run_in_threadpool(repo.attach_razorpay_order, order["id"], remote["id"])
    log_event(_log, "checkout started", {"order_id": order["id"], "razorpay_order_id": remote["id"], "total_minor": total, "lines": len(items), "guest": buyer.user_id is None})
    return {
        "order_id": order["id"], "razorpay_order_id": remote["id"], "key_id": settings.razorpay_key_id,
        "amount": total, "currency": currency,
        "prefill": {"name": buyer.name, "email": buyer.email, "contact": buyer.phone},
    }


@router.post("/checkout", dependencies=[Depends(rate_limit("checkout", 20, 600))])
async def checkout(
    body: Optional[CheckoutMeta] = None,
    user: CurrentUser = Depends(get_current_user), cart: CartRepo = Depends(get_cart_repo),
    catalog: CatalogRepo = Depends(warm_catalog), repo: OrdersRepo = Depends(get_orders_repo),
    backend: AuthBackend = Depends(get_backend), razorpay: RazorpayClient = Depends(get_razorpay),
):
    """Pay for everything currently in the server-side cart."""
    lines = await run_in_threadpool(cart.lines, user.id)
    return await _start_checkout(await _account_buyer(user, backend), lines, "cart", catalog, repo, razorpay,
                                 body.attribution if body else None, body.timezone if body else "", body.lang if body else "en",
                                 body.reminder_phone if body else "")


@router.post("/checkout/session", dependencies=[Depends(rate_limit("checkout", 20, 600))])
async def checkout_session(
    body: SessionCheckout, user: CurrentUser = Depends(get_current_user),
    catalog: CatalogRepo = Depends(warm_catalog), repo: OrdersRepo = Depends(get_orders_repo),
    backend: AuthBackend = Depends(get_backend), razorpay: RazorpayClient = Depends(get_razorpay),
):
    """Book a single session directly (the floating Book Your Session button), without touching the cart."""
    item = catalog.get(body.item_id)
    if item is None or not item["requires_schedule"]:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Please choose a session to book")
    line = {"item_id": body.item_id, "preferred_date": body.preferred_date, "preferred_time": body.preferred_time}
    return await _start_checkout(await _account_buyer(user, backend), [line], "direct", catalog, repo, razorpay,
                                 body.attribution, body.timezone, body.lang, body.reminder_phone)


@router.post("/checkout/guest", dependencies=[Depends(rate_limit("checkout", 20, 600))])
async def checkout_guest(
    body: GuestCheckout, catalog: CatalogRepo = Depends(warm_catalog), repo: OrdersRepo = Depends(get_orders_repo),
    razorpay: RazorpayClient = Depends(get_razorpay),
):
    """Pay with just an email. Never says whether that email already has an account."""
    lines = list({(i.item_id, i.preferred_date, i.preferred_time): i.model_dump() for i in body.items}.values())
    if len(body.full_name) < 2 and any((catalog.get(i["item_id"]) or {}).get("requires_schedule") for i in lines):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Please add your name so we know who the session is for")
    buyer = Buyer(email=body.email, name=body.full_name, phone=body.phone)
    return await _start_checkout(buyer, lines, "cart", catalog, repo, razorpay, body.attribution, body.timezone, body.lang, body.reminder_phone)


def _order_view(order: dict, items: list[dict], catalog: CatalogRepo | None = None) -> dict:
    out_items, lang = [], stored_lang(order)
    for i in items:
        view = {k: i.get(k) for k in ("item_id", "type", "title", "subtitle", "price_minor", "currency", "preferred_date", "preferred_time")}
        if catalog and is_deliverable(i["type"]) and order["status"] == "paid":
            # owner-only, expiring link to the download endpoint; the file's own address is never sent to the browser
            has_file = bool((catalog.get(i["item_id"]) or {}).get("pdf_url"))
            view["pdf_url"] = download_link(i["id"], PAGE_LINK_SECONDS, ui=lang) if has_file and i.get("id") else None
        out_items.append(view)
    view = {
        "id": order["id"], "status": order["status"], "total_minor": order["total_minor"], "currency": order["currency"],
        "paid_at": order.get("paid_at"), "created_at": order.get("created_at"), "items": out_items,
        "receipt_number": receipt_number(order["id"]),
    }
    if order["status"] == "paid" and any(is_deliverable(i["type"]) for i in items):
        # lets the checkout-success screen say where the book was sent and what to search for if it is not in the inbox
        view["confirmation_email"] = {"sent_to": order.get("email"), "search_for": subject_search(items, lang), "from": settings.resend_from_email}
    return view


async def _settle(body: VerifyRequest, owner: Optional[str], catalog: CatalogRepo, repo: OrdersRepo) -> dict:
    """`owner` is the signed-in user's id, or None for a guest; each can only settle their own kind of order."""
    order = await run_in_threadpool(repo.by_razorpay_id, body.razorpay_order_id)
    if order is None or order.get("user_id") != owner:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Order not found")
    if not rzp.verify_payment_signature(body.razorpay_order_id, body.razorpay_payment_id, body.razorpay_signature):
        log_event(_log, "payment signature rejected", {"order_id": order["id"]}, level=logging.WARNING)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Payment verification failed")
    paid = await fulfil_paid_order(repo, catalog, body.razorpay_order_id, body.razorpay_payment_id)
    return _order_view(paid, paid["items"], catalog)


@router.post("/checkout/verify", dependencies=[Depends(rate_limit("checkout-verify", 30, 600))])
async def verify_payment(
    body: VerifyRequest, user: CurrentUser = Depends(get_current_user),
    catalog: CatalogRepo = Depends(warm_catalog), repo: OrdersRepo = Depends(get_orders_repo),
):
    return await _settle(body, user.id, catalog, repo)


@router.post("/checkout/guest/verify", dependencies=[Depends(rate_limit("checkout-verify", 30, 600))])
async def verify_guest_payment(
    body: VerifyRequest, catalog: CatalogRepo = Depends(warm_catalog), repo: OrdersRepo = Depends(get_orders_repo),
):
    """Razorpay's signature proves the caller made this payment, so no sign-in is needed. Account orders still give 404."""
    return await _settle(body, None, catalog, repo)


async def _payment_link_paid(event: dict, payment: dict, catalog: CatalogRepo, repo: OrdersRepo, background: BackgroundTasks) -> dict:
    """A WhatsApp booking made by Mira was paid through its payment link (reference_id = our order id)."""
    link = ((event.get("payload") or {}).get("payment_link") or {}).get("entity") or {}
    order = await run_in_threadpool(repo.by_id, str(link.get("reference_id") or ""))
    if order is None:
        log_event(_log, "payment link for unknown order", {"reference_id": link.get("reference_id")}, level=logging.WARNING)
        return {"status": "unknown_order"}
    if payment.get("amount") != order["total_minor"] or payment.get("currency") != order["currency"]:
        log_event(_log, "payment link amount mismatch", {"order_id": order["id"], "paid": payment.get("amount")}, level=logging.ERROR)
        return {"status": "amount_mismatch"}
    rp_order = payment.get("order_id") or ""
    if not rp_order:
        return {"status": "ignored"}
    if order.get("razorpay_order_id") != rp_order:
        await run_in_threadpool(repo.attach_razorpay_order, order["id"], rp_order)
    was_paid = order["status"] == "paid"
    paid = await fulfil_paid_order(repo, catalog, rp_order, payment.get("id", ""))  # errors -> 500 so Razorpay retries
    if paid and not was_paid and order.get("source") == "whatsapp":
        from app.modules.mira.service import confirm_paid_on_whatsapp  # lazy: keeps orders free of Mira when it is off

        background.add_task(confirm_paid_on_whatsapp, paid)
    return {"status": "ok"}


@router.post("/webhooks/razorpay")
async def razorpay_webhook(request: Request, background: BackgroundTasks, x_razorpay_signature: Optional[str] = Header(default=None),
                           catalog: CatalogRepo = Depends(warm_catalog), repo: OrdersRepo = Depends(get_orders_repo)):
    """Source of truth for payments: still settles the order if the customer closed the tab before /checkout/verify."""
    raw = await request.body()
    if not rzp.verify_webhook_signature(raw, x_razorpay_signature or ""):
        log_event(_log, "webhook signature rejected", {"bytes": len(raw)}, level=logging.WARNING)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Invalid signature")
    try:
        event = json.loads(raw)
        entity = event["payload"]["payment"]["entity"]
    except (ValueError, KeyError, TypeError):
        return {"status": "ignored"}  # e.g. refund or other events we do not handle
    if event.get("event") == "payment_link.paid":
        return await _payment_link_paid(event, entity, catalog, repo, background)
    if event.get("event") not in _WEBHOOK_EVENTS:
        return {"status": "ignored"}

    order = await run_in_threadpool(repo.by_razorpay_id, entity.get("order_id", ""))
    if order is None:
        log_event(_log, "webhook for unknown order", {"razorpay_order_id": entity.get("order_id")}, level=logging.WARNING)
        return {"status": "unknown_order"}  # 200: retrying cannot fix it
    if entity.get("amount") != order["total_minor"] or entity.get("currency") != order["currency"]:
        log_event(_log, "webhook amount mismatch", {"order_id": order["id"], "paid": entity.get("amount"), "expected": order["total_minor"]}, level=logging.ERROR)
        return {"status": "amount_mismatch"}
    await fulfil_paid_order(repo, catalog, entity["order_id"], entity.get("id", ""))  # errors -> 500 so Razorpay retries
    return {"status": "ok"}


@router.get("/orders")
async def my_orders(
    user: CurrentUser = Depends(get_current_user), repo: OrdersRepo = Depends(get_orders_repo),
    catalog: CatalogRepo = Depends(warm_catalog),
):
    orders = await run_in_threadpool(repo.for_user, user.id)
    return {"orders": [_order_view(o, o.get("order_items", []), catalog) for o in orders]}


@router.get("/availability", dependencies=[Depends(rate_limit("availability", 120, 60))])
async def availability(day: date = Query(alias="date"), repo: OrdersRepo = Depends(get_orders_repo)):
    today = today_sgt()
    if day < today or day > today + timedelta(days=BOOKING_WINDOW_DAYS):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f"Choose a date within the next {BOOKING_WINDOW_DAYS} days")
    unavailable = {*await run_in_threadpool(repo.unavailable_slots, day.isoformat()), *closed_slots(day)}
    return {"date": day.isoformat(), "slots": [{"time": s, "available": s not in unavailable} for s in SLOTS]}
