"""One card per person: accounts, Contact Us leads, retreat enquiries and orders joined by email.

Pure functions over plain rows, no database here. Nothing is copied or stored: a card is put together
from the original records each time, so it can never disagree with them.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Iterable, Optional

from app.core.dates import karmic, parse_ts
from app.modules.leads.followup import STEPS, common_status, is_waiting, wants_reply

FORM_LABELS = {
    "contact_us": "Contact Us form", "numbersayso_app": "Free reading app",
    "wiztec": "WizTec business enquiry", "tarot_app": "Free tarot game", "soulmate_sketch": "Soulmate Sketch page",
    "whatsapp_mira": "WhatsApp (Mira)",
}
SOURCE_LABELS = {"website": "website form", "whatsapp": "WhatsApp", "email": "email", "phone": "phone", "mira": "Mira", "make": "Make.com"}


def norm_email(v) -> str:
    return str(v or "").strip().lower()


def dobs_by_email(profiles: Iterable[dict], leads: Iterable[dict]) -> dict[str, list[str]]:
    """Every date of birth given with an email, the person's own first: the account's, then the earliest lead's.
    (People also use the free reading app for family members, with their own email.)"""
    out: dict[str, list[str]] = {}
    for r in [*profiles, *sorted(leads, key=lambda x: str(x.get("created_at") or ""))]:
        email, dob = norm_email(r.get("email")), r.get("dob")
        if email and dob and str(dob) not in out.setdefault(email, []):
            out[email].append(str(dob))
    return out


def person_key(kind: str, row: dict) -> str:
    """The email; a record without one (e.g. logged from WhatsApp with only a phone) is its own person."""
    return norm_email(row.get("email")) or f"{kind}:{row.get('id')}"


def _first(rows: Iterable[dict], *fields: str) -> str:
    for r in rows:
        for f in fields:
            if (r.get(f) or "").strip():
                return r[f].strip()
    return ""


def build_person(key: str, group: dict[str, list[dict]], now: datetime) -> dict:
    profile = group["profiles"][0] if group["profiles"] else {}
    requests = group["leads"] + group["enquiries"]
    newest = sorted(requests + group["orders"], key=lambda r: str(r.get("created_at") or ""), reverse=True)
    everything = [r for rows in group.values() for r in rows]
    times = sorted(t for t in (parse_ts(r.get("created_at")) for r in everything) if t)
    paid = [o for o in group["orders"] if o.get("status") == "paid"]
    spent: dict[str, int] = {}
    for o in paid:
        cur = o.get("currency") or "SGD"
        spent[cur] = spent.get(cur, 0) + int(o.get("total_minor") or 0)

    dobs = [d for ds in dobs_by_email(group["profiles"], group["leads"]).values() for d in ds] or \
           [str(r["dob"]) for r in group["leads"] if r.get("dob")]
    numbers = list(dict.fromkeys(n for n in map(karmic, dobs) if n))
    steps = [common_status(r.get("status")) for r in requests]
    # Someone who expects an answer comes first, then customers, then the usual order.
    if any(s == "new" and wants_reply(r) for s, r in zip(steps, requests)):
        status = "new"
    elif paid or "customer" in steps:
        status = "customer"
    else:
        status = next((s for s in ("new", "replied", "closed") if s in steps), "")
    waiting = [r for r in requests if is_waiting(r, now)]
    oldest = sorted(everything, key=lambda r: str(r.get("created_at") or ""))
    return {
        "key": key,
        "email": key if "@" in key else "",
        "name": _first([profile, *newest], "full_name", "name", "customer_name"),
        "phone": _first([profile, *newest], "phone"),
        "country": _first(newest, "country"),
        "dob": dobs[0] if dobs else None,
        "number": numbers[0] if numbers else None,
        "other_numbers": numbers[1:],
        "status": status,
        "waiting": bool(waiting),
        "waiting_since": min((str(r["created_at"]) for r in waiting), default=None),
        "account": bool(profile),
        "verified": bool(profile.get("email_verified")),
        "unsubscribed": bool(profile.get("is_unsubscribed")),
        "channel": _first(oldest, "channel"),
        "counts": {"leads": len(group["leads"]), "enquiries": len(group["enquiries"]), "orders": len(paid)},
        "spent": [{"currency": c, "minor": m} for c, m in sorted(spent.items())],
        "first_seen": times[0].isoformat() if times else None,
        "last_seen": times[-1].isoformat() if times else None,
    }


def group_rows(rows: dict[str, list[dict]]) -> dict[str, dict[str, list[dict]]]:
    groups: dict[str, dict[str, list[dict]]] = {}
    for kind, items in rows.items():
        for r in items:
            groups.setdefault(person_key(kind, r), {k: [] for k in rows})[kind].append(r)
    return groups


def build_people(rows: dict[str, list[dict]], now: datetime) -> list[dict]:
    """`rows` has the keys profiles, leads, enquiries and orders. Newest activity first."""
    people = [build_person(k, g, now) for k, g in group_rows(rows).items()]
    return sorted(people, key=lambda p: p["last_seen"] or "", reverse=True)


def matches(person: dict, q: str) -> bool:
    term = q.strip().lower()
    if not term:
        return True
    if any(term in (person[f] or "").lower() for f in ("name", "email", "phone", "country")):
        return True
    digits = re.sub(r"\D", "", term)
    return len(digits) >= 4 and digits in re.sub(r"\D", "", person["phone"])


def select(people: list[dict], status: Optional[str], number: Optional[int], q: str) -> tuple[list[dict], dict]:
    """The people to show, plus the counts for the filter buttons (which follow the search and the number)."""
    found = [p for p in people if matches(p, q)]
    by_number = {str(n): sum(p["number"] == n for p in found) for n in range(1, 10)}
    if number:
        found = [p for p in found if p["number"] == number]
    counts = {"all": len(found), "waiting": sum(p["waiting"] for p in found), **{s: sum(p["status"] == s for p in found) for s in STEPS}}
    if status == "waiting":
        found = sorted((p for p in found if p["waiting"]), key=lambda p: p["waiting_since"])  # longest wait first
    elif status:
        found = [p for p in found if p["status"] == status]
    return found, {"status": counts, "number": by_number}


def _titles(order: dict) -> str:
    return ", ".join(i.get("title") or "" for i in order.get("order_items") or [])


def timeline(rows: dict[str, list[dict]], email_labels: dict[str, str], now: datetime) -> list[dict]:
    """Everything one person did and was sent, newest first. Leads and enquiries carry their status and notes."""
    out: list[dict] = []

    def add(kind, at, title, detail="", **extra):
        out.append({"type": kind, "at": at, "title": title, "detail": detail, **extra})

    def request(r):
        return {"id": r["id"], "status": common_status(r.get("status")), "admin_notes": r.get("admin_notes") or "",
                "wants_reply": wants_reply(r), "waiting": is_waiting(r, now), "marketing_consent": bool(r.get("marketing_consent")),
                "status_changed_by": r.get("status_changed_by") or "", "status_changed_at": r.get("status_changed_at")}

    for r in rows["profiles"]:
        add("account", r.get("created_at"), "Opened a website account", "" if r.get("email_verified") else "Email not confirmed yet")
    for r in rows["leads"]:
        add("lead", r.get("created_at"), FORM_LABELS.get(r.get("form") or "contact_us", "Website form"), number=karmic(r.get("dob")), **request(r))
    for r in rows["enquiries"]:
        guests = r.get("guests")
        parts = [r.get("preferred_dates"), f"{guests} {'person' if guests == 1 else 'people'}" if guests else "", r.get("country"), r.get("message")]
        source = SOURCE_LABELS.get(r.get("source") or "", "other")
        add("enquiry", r.get("created_at"), f"Retreat enquiry ({source})", " · ".join(p for p in parts if p), **request(r))
    for r in rows["orders"]:
        money = {"currency": r.get("currency") or "SGD", "minor": int(r.get("total_minor") or 0)}
        if r.get("status") == "paid":
            add("order", r.get("paid_at") or r.get("created_at"), "Paid", _titles(r), **money)
        else:
            add("unpaid", r.get("created_at"), "Started a payment, not finished", _titles(r), **money)
    for r in rows.get("bookings", []):
        add("booking", r.get("created_at"), f"Booked {r.get('service_title') or 'a session'}",
            f"{r.get('booking_date')} · {r.get('slot')} · {r.get('status')}")
    for r in rows.get("emails", []):
        kind = r.get("kind") or ""
        if kind.startswith(("otp-", "job-")):
            continue
        label = email_labels.get(kind, kind.replace("-", " ").capitalize())
        add("email", r.get("created_at"), f"We emailed: {label}", "" if r.get("status") == "sent" else f"Not delivered ({r.get('status')})")
    return sorted(out, key=lambda e: parse_ts(e["at"]).timestamp() if parse_ts(e["at"]) else 0, reverse=True)
