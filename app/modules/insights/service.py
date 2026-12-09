"""Turns raw rows into the totals the Insights tab draws. Pure functions: easy to test, no database here.

Nothing personal leaves this module: only counts, sums and labels.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

SGT = ZoneInfo("Asia/Singapore")

# email_log kinds → plain labels, in the order the tab lists them
EMAIL_LABELS = {
    "welcome": "Welcome (new account)",
    "purchase": "Order confirmation and receipt",
    "followup": "Follow-up after purchase",
    "birthday": "Birthday wishes",
    "retreat-ack": "Retreat thank-you",
    "retreat-notify": "Retreat notice to the team",
    "newsletter": "Newsletter",
    "newsletter-test": "Newsletter test",
    "otp-signup": "Sign-up codes",
    "otp-reset": "Password reset codes",
    "otp-admin": "Admin sign-in codes",
    "grekz-book": "Grekz Book (free reading follow-up)",
    "grekz-report": "Grekz Monday report",
}

# enquiry sources recorded by hand → the same channel labels as the website's first-visit tracking
_SOURCE_CHANNEL = {"whatsapp": "whatsapp", "email": "email", "phone": "phone", "mira": "mira", "make": "other", "other": "other"}


def parse_ts(v) -> Optional[datetime]:
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def bucket_kind(days: int) -> str:
    return "day" if days <= 31 else ("week" if days <= 120 else "month")


def bucket_start(dt: datetime, kind: str) -> date:
    d = dt.astimezone(SGT).date()
    if kind == "week":
        return d - timedelta(days=d.weekday())
    if kind == "month":
        return d.replace(day=1)
    return d


def buckets(since: datetime, until: datetime, kind: str) -> list[date]:
    out, cur, end = [], bucket_start(since, kind), bucket_start(until, kind)
    while cur <= end:
        out.append(cur)
        if kind == "month":
            cur = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
        else:
            cur += timedelta(days=7 if kind == "week" else 1)
    return out


def bucket_label(d: date, kind: str) -> str:
    return d.strftime("%b %Y") if kind == "month" else d.strftime("%d %b")


def in_range(rows: Iterable[dict], since: datetime, until: datetime, field: str = "created_at") -> list[dict]:
    out = []
    for r in rows:
        t = parse_ts(r.get(field))
        if t and since <= t < until:
            out.append(r)
    return out


def karmic(dob) -> Optional[int]:
    s = str(dob or "")
    if len(s) < 10 or not s[:4].isdigit():
        return None
    digits = [int(c) for c in s[:10] if c.isdigit()]
    n = sum(digits)
    while n > 9:
        n = sum(int(c) for c in str(n))
    return n or None


def channel_of(row: dict, kind: str) -> str:
    """The dashboard's channel for one contact. Rows from before tracking started say 'unknown'."""
    ch = (row.get("channel") or "").strip()
    if ch:
        return ch
    if kind == "enquiry":
        mapped = _SOURCE_CHANNEL.get(row.get("source") or "")
        if mapped:
            return mapped
    return "unknown"


def product_group(line: dict) -> str:
    t, item = line.get("type") or "", line.get("item_id") or ""
    if t == "book":
        return "Numbers Say So books" if item[5:].isdigit() else "Old Fart's guides"  # book-1 ... book-9
    return {"course": "Course sets", "service": "One-to-one sessions", "retreat": "Retreats"}.get(t, "Other")


def _pct_change(now: float, before: float) -> Optional[float]:
    if not before:
        return None
    return round((now - before) / before * 100, 1)


def summarise(
    *, days: int, now: datetime, profiles: list[dict], enquiries: list[dict], enquiry_status: list[dict],
    leads: list[dict], orders: list[dict], email_log: list[dict], newsletters: list[dict],
) -> dict:
    """Everything except Google Analytics and Mira, which the router adds when they are connected.
    `enquiries`, `leads`, `orders`, `email_log` and `newsletters` must cover two periods (for the comparison);
    `profiles` and `enquiry_status` are all-time."""
    until = now
    since = now - timedelta(days=days)
    prev = since - timedelta(days=days)
    kind = bucket_kind(days)

    p_now, p_prev = in_range(profiles, since, until), in_range(profiles, prev, since)
    e_now, e_prev = in_range(enquiries, since, until), in_range(enquiries, prev, since)
    l_now, l_prev = in_range(leads, since, until), in_range(leads, prev, since)

    # -- contacts over time -----------------------------------------------------------------
    series = {b: {"signups": 0, "enquiries": 0, "contact_leads": 0} for b in buckets(since, until, kind)}
    for key, rows in (("signups", p_now), ("enquiries", e_now), ("contact_leads", l_now)):
        for r in rows:
            b = bucket_start(parse_ts(r["created_at"]), kind)
            if b in series:
                series[b][key] += 1
    contacts_series = [{"start": b.isoformat(), "label": bucket_label(b, kind), **v} for b, v in series.items()]

    # -- where they came from -----------------------------------------------------------------
    src = Counter()
    for r in p_now:
        src[channel_of(r, "signup")] += 1
    for r in e_now:
        src[channel_of(r, "enquiry")] += 1
    for r in l_now:
        src[channel_of(r, "lead")] += 1
    sources = [{"channel": k, "count": v} for k, v in src.most_common()]

    # -- money --------------------------------------------------------------------------------
    paid = [o for o in orders if o.get("status") == "paid"]
    paid_now = in_range(paid, since, until, "paid_at")
    paid_prev = in_range(paid, prev, since, "paid_at")

    def revenue(rows):
        out = defaultdict(int)
        for o in rows:
            out[o.get("currency") or "SGD"] += int(o.get("total_minor") or 0)
        return out

    rev_now, rev_prev = revenue(paid_now), revenue(paid_prev)
    revenue_list = [{"currency": c, "minor": rev_now.get(c, 0), "previous_minor": rev_prev.get(c, 0)}
                    for c in sorted(set(rev_now) | set(rev_prev))]

    sales_kind = "month" if days > 31 else "day" if days <= 7 else "week"
    sales = {b: defaultdict(int) for b in buckets(since, until, sales_kind)}
    for o in paid_now:
        b = bucket_start(parse_ts(o["paid_at"]), sales_kind)
        if b in sales:
            sales[b][o.get("currency") or "SGD"] += int(o.get("total_minor") or 0)
    sales_series = [{"start": b.isoformat(), "label": bucket_label(b, sales_kind), "by_currency": dict(v)} for b, v in sales.items()]

    groups: dict[tuple[str, str], dict] = {}
    for o in paid_now:
        for line in o.get("order_items") or []:
            g = product_group(line)
            cur = line.get("currency") or o.get("currency") or "SGD"
            row = groups.setdefault((g, cur), {"group": g, "currency": cur, "items": 0, "minor": 0})
            row["items"] += 1
            row["minor"] += int(line.get("price_minor") or 0)
    products = sorted(groups.values(), key=lambda r: -r["minor"])

    buyers_channel = Counter(channel_of(o, "order") for o in paid_now)

    # -- funnel (visitors are added from Google Analytics) ---------------------------------------
    started = {o.get("email") or o.get("id") for o in in_range(orders, since, until)}
    buyers = {o.get("email") or o.get("id") for o in paid_now}
    funnel = {
        "visitors": None,
        "contacts": len(p_now) + len(e_now) + len(l_now),
        "verified": sum(1 for p in p_now if p.get("email_verified")),
        "checkout_started": len(started),
        "paid": len(buyers),
    }

    # -- detail completeness (all accounts) -------------------------------------------------------
    total = len(profiles)
    completeness = {
        "total": total,
        "name": sum(1 for p in profiles if (p.get("full_name") or "").strip()),
        "email": total,
        "verified": sum(1 for p in profiles if p.get("email_verified")),
        "dob": sum(1 for p in profiles if p.get("dob")),
        "phone": sum(1 for p in profiles if (p.get("phone") or "").strip()),
        "subscribed": sum(1 for p in profiles if not p.get("is_unsubscribed")),
    }

    # -- birthdays and karmic numbers (accounts + Contact Us leads) --------------------------------
    today = now.astimezone(SGT).date()
    soon = {(today + timedelta(days=i)).strftime("%m-%d") for i in range(7)}
    dobs = [p.get("dob") for p in profiles if p.get("dob")] + [l.get("dob") for l in leads if l.get("dob")]
    by_month = [0] * 12
    karmic_counts = [0] * 9
    upcoming = 0
    for d in dobs:
        s = str(d)
        if len(s) >= 10 and s[5:7].isdigit():
            by_month[int(s[5:7]) - 1] += 1
            if s[5:10] in soon:
                upcoming += 1
        k = karmic(s)
        if k:
            karmic_counts[k - 1] += 1
    birthdays = {"with_dob": len(dobs), "next_7_days": upcoming, "by_month": by_month, "karmic": karmic_counts}

    # -- messages ---------------------------------------------------------------------------------
    log_now = in_range(email_log, since, until)
    per_kind: dict[str, dict] = {}
    for r in log_now:
        k = r.get("kind") or "other"
        row = per_kind.setdefault(k, {"kind": k, "label": EMAIL_LABELS.get(k, k.replace("-", " ").capitalize()), "sent": 0, "failed": 0, "pending": 0})
        st = r.get("status") or "pending"
        row[st if st in ("sent", "failed") else "pending"] += 1
    order_index = {k: i for i, k in enumerate(EMAIL_LABELS)}
    emails = sorted(per_kind.values(), key=lambda r: order_index.get(r["kind"], 99))
    emails_prev = in_range(email_log, prev, since)
    nl_now = in_range(newsletters, since, until, "started_at")
    newsletter = {"campaigns": len(nl_now), "sent": sum(n.get("sent_count") or 0 for n in nl_now),
                  "failed": sum(n.get("failed_count") or 0 for n in nl_now)}

    # -- follow-ups ----------------------------------------------------------------------------------
    status_counts = Counter(r.get("status") or "new" for r in enquiry_status)
    waiting = sum(1 for r in enquiry_status if r.get("status") == "new" and (parse_ts(r.get("created_at")) or now) < now - timedelta(hours=24))
    lead_status = Counter(l.get("status") or "new" for l in leads)

    sent_now = sum(r["sent"] for r in emails)
    failed_now = sum(r["failed"] for r in emails)
    kpis = {
        "new_contacts": {"value": funnel["contacts"], "previous": len(p_prev) + len(e_prev) + len(l_prev)},
        "signups": {"value": len(p_now), "previous": len(p_prev)},
        "retreat_enquiries": {"value": len(e_now), "previous": len(e_prev)},
        "contact_leads": {"value": len(l_now), "previous": len(l_prev)},
        "free_reading_leads": {"value": sum(1 for l in l_now if l.get("form") == "numbersayso_app"),
                               "previous": sum(1 for l in l_prev if l.get("form") == "numbersayso_app")},
        "paid_orders": {"value": len(paid_now), "previous": len(paid_prev)},
        "emails": {"sent": sent_now, "failed": failed_now,
                   "previous_sent": sum(1 for r in emails_prev if r.get("status") == "sent")},
    }
    for v in kpis.values():
        if "value" in v:
            v["change_pct"] = _pct_change(v["value"], v["previous"])

    return {
        "period": {"days": days, "since": since.isoformat(), "until": until.isoformat(), "bucket": kind, "sales_bucket": sales_kind},
        "kpis": kpis,
        "revenue": revenue_list,
        "contacts_series": contacts_series,
        "sources": sources,
        "buyer_sources": [{"channel": k, "count": v} for k, v in buyers_channel.most_common()],
        "funnel": funnel,
        "completeness": completeness,
        "sales_series": sales_series,
        "products": products,
        "birthdays": birthdays,
        "emails": emails,
        "newsletter": newsletter,
        "enquiries": {"by_status": {s: status_counts.get(s, 0) for s in ("new", "replied", "booked", "closed")}, "waiting_24h": waiting},
        "contact_leads": {"by_status": {s: lead_status.get(s, 0) for s in ("new", "replied", "customer", "closed")}},
    }


def summarise_whatsapp(*, days: int, now: datetime, events: list[dict], new_contacts: list[dict], known: set[str]) -> dict:
    """WhatsApp totals: messages, people, new contacts, customers among them and how fast they got an answer.
    `events` must cover two periods (for the comparison). No text or numbers are involved, only hashed contacts."""
    until, since = now, now - timedelta(days=days)
    prev = since - timedelta(days=days)
    kind = bucket_kind(days)
    ev = [dict(e, _t=parse_ts(e.get("occurred_at"))) for e in events]
    ev = [e for e in ev if e["_t"]]
    cur = [e for e in ev if since <= e["_t"] < until]
    before = [e for e in ev if prev <= e["_t"] < since]
    inbound = [e for e in cur if e.get("direction") == "in"]
    people = {e["contact"] for e in inbound}

    series = {b: {"in": 0, "out": 0} for b in buckets(since, until, kind)}
    for e in cur:
        b = bucket_start(e["_t"], kind)
        if b in series:
            series[b]["in" if e.get("direction") == "in" else "out"] += 1

    # Reply times: a customer message that starts a wait (their first, or first after our last reply)
    # is answered by our next outgoing message to them.
    waits, last_dir, waiting_since = [], {}, {}
    for e in sorted(ev, key=lambda x: x["_t"]):
        c = e["contact"]
        if e.get("direction") == "in":
            if last_dir.get(c) != "in":
                waiting_since[c] = e["_t"]
        elif c in waiting_since:
            start = waiting_since.pop(c)
            if since <= start < until:
                waits.append((e["_t"] - start).total_seconds() / 60)
        last_dir[c] = e.get("direction")
    open_waits = [t for t in waiting_since.values() if since <= t < until]
    started = len(waits) + len(open_waits)
    within_24h = sum(1 for m in waits if m <= 24 * 60)
    waits.sort()
    median = round(waits[len(waits) // 2], 1) if waits else None
    unanswered_24h = sum(1 for t in open_waits if t < now - timedelta(hours=24))

    msgs_in_prev = sum(1 for e in before if e.get("direction") == "in")
    return {
        "configured": True,
        "messages_in": len(inbound),
        "messages_in_previous": msgs_in_prev,
        "change_pct": _pct_change(len(inbound), msgs_in_prev),
        "messages_out": sum(1 for e in cur if e.get("direction") == "out"),
        "from_phone": sum(1 for e in cur if e.get("origin") == "phone_app"),
        "people": len(people),
        "customers": len(people & known),
        "new_contacts": len(in_range(new_contacts, since, until, "first_seen")),
        "answered_24h_pct": round(within_24h / started * 100) if started else None,
        "median_reply_minutes": median,
        "waiting_over_24h": unanswered_24h,
        "series": [{"start": b.isoformat(), "label": bucket_label(b, kind), **v} for b, v in series.items()],
    }
