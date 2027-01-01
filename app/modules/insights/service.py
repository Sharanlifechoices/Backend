"""Turns raw rows into the totals the Insights tab draws. Pure functions: easy to test, no database here.

Nothing personal leaves this module: only counts, sums and labels.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

from app.core.dates import karmic, parse_ts
from app.modules.insights.ga4 import LANG_EVENTS, LANGS, language_of
from app.modules.leads.followup import is_waiting
from app.modules.people.service import dobs_by_email, norm_email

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
# email_log rows whose kind starts with this are markers, not emails (the daily job's "I ran" line).
MARKER_PREFIX = "job-"
# GA4 campaign names that mean "no campaign".
_NO_CAMPAIGN = {"", "(not set)", "(direct)", "(organic)", "(referral)", "(none)", "(cross-network)"}

# enquiry sources recorded by hand → the same channel labels as the website's first-visit tracking
_SOURCE_CHANNEL = {"whatsapp": "whatsapp", "email": "email", "phone": "phone", "mira": "mira", "make": "other", "other": "other"}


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


def leads_by_number(contacts: list[dict], paid: list[dict], profiles: list[dict], leads: list[dict]) -> dict:
    """How many different people got in touch, and how many bought, per number 1-9. People are matched by email;
    those whose date of birth we do not have are counted as unknown."""
    numbers = {e: karmic(d[0]) for e, d in dobs_by_email(profiles, leads).items()}

    def split(rows: list[dict]) -> Counter:
        seen: dict[str, Optional[int]] = {}
        for r in rows:
            email = norm_email(r.get("email"))
            key = email or str(r.get("id") or r.get("user_id"))
            seen[key] = seen.get(key) or numbers.get(email) or karmic(r.get("dob"))
        return Counter(seen.values())
    people, buyers = split(contacts), split(paid)
    return {"numbers": [{"number": n, "people": people[n], "buyers": buyers[n]} for n in range(1, 10)],
            "unknown": {"people": people[None], "buyers": buyers[None]}}


def language_totals(contacts: list[dict], paid: list[dict]) -> dict:
    """New contacts and paid orders by the language of the first page the person opened (from the stored first visit).
    Rows without a stored first page are counted as not recorded."""
    out = {k: {"language": k, "contacts": 0, "orders": 0} for k in LANGS}
    unknown = {"contacts": 0, "orders": 0}
    for key, rows in (("contacts", contacts), ("orders", paid)):
        for r in rows:
            page = (r.get("landing") or "").strip()
            (out[language_of(page)] if page else unknown)[key] += 1
    return {"languages": list(out.values()), "not_recorded": unknown}


def merge_languages(db: dict, ga: dict) -> dict:
    """Google Analytics numbers next to our own, per language. Without Google Analytics those stay None (not zero)."""
    seen = {r["language"]: r for r in (ga.get("languages") or [])}
    keys = ("visitors", "views", *LANG_EVENTS)
    return {**db, "analytics": bool(seen), "languages": [{**r, **{k: (seen.get(r["language"]) or {}).get(k) for k in keys}} for r in db["languages"]]}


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
    leads: list[dict], orders: list[dict], email_log: list[dict], newsletters: list[dict], new_leads: Iterable[dict] = (),
) -> dict:
    """Everything except Google Analytics and Mira, which the router adds when they are connected.
    `enquiries`, `leads`, `orders`, `email_log` and `newsletters` must cover two periods (for the comparison);
    `profiles` and `enquiry_status` are all-time. `new_leads` are the Contact Us leads still marked new."""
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
    email_log = [r for r in email_log if not (r.get("kind") or "").startswith(MARKER_PREFIX)]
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
    waiting = sum(is_waiting(r, now) for r in enquiry_status)
    leads_waiting = sum(is_waiting(l, now) for l in new_leads)
    lead_status = Counter(l.get("status") or "new" for l in leads)

    # -- WizTec (business enquiries from /wiztec) and campaigns ------------------------------------------
    wiztec_now = sum(1 for l in l_now if l.get("form") == "wiztec")
    wiztec_prev = sum(1 for l in l_prev if l.get("form") == "wiztec")
    campaigns = campaign_totals(p_now + e_now + l_now, paid_now)

    sent_now = sum(r["sent"] for r in emails)
    failed_now = sum(r["failed"] for r in emails)
    kpis = {
        "new_contacts": {"value": funnel["contacts"], "previous": len(p_prev) + len(e_prev) + len(l_prev)},
        "signups": {"value": len(p_now), "previous": len(p_prev)},
        "retreat_enquiries": {"value": len(e_now), "previous": len(e_prev)},
        "contact_leads": {"value": len(l_now), "previous": len(l_prev)},
        "free_reading_leads": {"value": sum(1 for l in l_now if l.get("form") == "numbersayso_app"),
                               "previous": sum(1 for l in l_prev if l.get("form") == "numbersayso_app")},
        "wiztec_leads": {"value": wiztec_now, "previous": wiztec_prev},
        "tarot_leads": {"value": sum(1 for l in l_now if l.get("form") == "tarot_app"),
                        "previous": sum(1 for l in l_prev if l.get("form") == "tarot_app")},
        "soulmate_sketch_leads": {"value": sum(1 for l in l_now if l.get("form") == "soulmate_sketch"),
                                  "previous": sum(1 for l in l_prev if l.get("form") == "soulmate_sketch")},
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
        "leads_by_number": leads_by_number(p_now + e_now + l_now, paid_now, profiles, leads),
        "emails": emails,
        "newsletter": newsletter,
        "enquiries": {"by_status": {s: status_counts.get(s, 0) for s in ("new", "replied", "booked", "closed")}, "waiting_24h": waiting},
        "contact_leads": {"by_status": {s: lead_status.get(s, 0) for s in ("new", "replied", "customer", "closed")}, "waiting_24h": leads_waiting},
        "campaigns": campaigns,
        "languages": language_totals(p_now + e_now + l_now, paid_now),
    }


def campaign_of(row: dict) -> str:
    """The utm_campaign a person first arrived with ("numbersayso"), lower-case, or '' for none."""
    c = (row.get("campaign") or "").strip().lower()
    return "" if c in _NO_CAMPAIGN else c


def campaign_totals(contacts: list[dict], paid: list[dict]) -> dict[str, dict]:
    """New contacts, paid orders and sales per campaign tag, from the first-visit details we store."""
    out: dict[str, dict] = {}

    def row(c):
        return out.setdefault(c, {"campaign": c, "contacts": 0, "orders": 0, "sales": {}})
    for r in contacts:
        c = campaign_of(r)
        if c:
            row(c)["contacts"] += 1
    for o in paid:
        c = campaign_of(o)
        if c:
            x = row(c)
            x["orders"] += 1
            cur = o.get("currency") or "SGD"
            x["sales"][cur] = x["sales"].get(cur, 0) + int(o.get("total_minor") or 0)
    return out


def merge_campaigns(db: dict[str, dict], ga: dict) -> list[dict]:
    """One row per campaign: Google Analytics visits and shop page views next to our own contacts and sales."""
    rows = {k: {"campaign": k, "visits": None, "shop_views": None, **v} for k, v in db.items()}
    have_ga = ga.get("configured") and "error" not in ga
    if have_ga:
        for r in rows.values():
            r["visits"], r["shop_views"] = 0, 0
        for g in ga.get("campaigns") or []:
            c = (g.get("campaign") or "").strip().lower()
            if c in _NO_CAMPAIGN:
                continue
            r = rows.setdefault(c, {"campaign": c, "visits": 0, "shop_views": 0, "contacts": 0, "orders": 0, "sales": {}})
            r["visits"] = (r["visits"] or 0) + int(g.get("sessions") or 0)
            r["shop_views"] = (r["shop_views"] or 0) + int(g.get("shop_views") or 0)
    return sorted(rows.values(), key=lambda r: (-(r["orders"]), -(r["contacts"]), -(r["visits"] or 0), r["campaign"]))


def _age(now: datetime, ts) -> Optional[float]:
    t = parse_ts(ts)
    return (now - t).total_seconds() / 3600 if t else None


def _latest(rows: Iterable[dict], field: str = "created_at") -> Optional[str]:
    ts = [t for t in (parse_ts(r.get(field)) for r in rows) if t]
    return max(ts).isoformat() if ts else None


def _wait(t: timedelta) -> str:
    hours = int(t.total_seconds() // 3600)
    return f"{hours} hours" if hours < 48 else f"{hours // 24} days"


def summarise_health(
    *, now: datetime, profiles: list[dict], enquiries: list[dict], leads: list[dict], orders: list[dict],
    email_log: list[dict], job_run: Optional[dict], ga: dict, mira: dict, whatsapp: dict, whatsapp_last: Optional[str],
    new_leads: Iterable[dict] = (),
) -> list[dict]:
    """Is every feed still sending data? One line each: state ok / warn / bad / off, a plain sentence and
    the last time data arrived. Rows may cover any period; only the newest matter."""
    out = []

    def add(key, label, state, detail, last=None):
        out.append({"key": key, "label": label, "state": state, "detail": detail, "last": last})

    # Daily job (birthdays, follow-ups, clean-up), called by cron-job.org once a day.
    if not job_run:
        add("daily_job", "Daily job", "warn", "No run recorded yet. It is recorded from this update on; check cron-job.org if this stays.")
    else:
        h = _age(now, job_run.get("created_at"))
        if h is not None and h > 36:
            add("daily_job", "Daily job", "bad", "Has not run for more than a day and a half. Check cron-job.org.", job_run.get("created_at"))
        elif job_run.get("status") == "failed":
            add("daily_job", "Daily job", "warn", "Ran, but one part stopped with an error. Check the Render log.", job_run.get("created_at"))
        else:
            add("daily_job", "Daily job", "ok", "Birthday emails, follow-ups and clean-up ran on time.", job_run.get("created_at"))

    # Emails
    emails = [r for r in email_log if not (r.get("kind") or "").startswith(MARKER_PREFIX)]
    week = [r for r in emails if (_age(now, r.get("created_at")) or 1e9) <= 24 * 7]
    failed = sum(1 for r in week if r.get("status") == "failed")
    last_sent = _latest(r for r in emails if r.get("status") == "sent")
    if failed:
        add("emails", "Emails", "bad" if failed >= 3 else "warn", f"{failed} failed in the last 7 days. See the Emails card.", last_sent)
    else:
        add("emails", "Emails", "ok", "No failed emails in the last 7 days.", last_sent)

    # Replies: anyone who asked us something and is still marked new after 24 hours.
    late = {"retreat enquiry": [r for r in enquiries if is_waiting(r, now)], "lead": [r for r in new_leads if is_waiting(r, now)]}
    n_late = sum(len(v) for v in late.values())
    if n_late:
        plural = {"retreat enquiry": "retreat enquiries", "lead": "leads"}
        parts = " and ".join(f"{len(v)} {k if len(v) == 1 else plural[k]}" for k, v in late.items() if v)
        oldest = min(parse_ts(r["created_at"]) for v in late.values() for r in v)
        add("replies", "Replies", "bad", f"{parts} waiting more than 24 hours for an answer. "
            f"The longest wait is {_wait(now - oldest)}. See the People tab.")
    else:
        add("replies", "Replies", "ok", "Nobody has waited more than 24 hours for an answer.")

    # Website forms: quiet is possible, but a whole week with nobody at all is worth a look.
    last_contact = _latest(list(profiles) + list(enquiries) + list(leads))
    h = _age(now, last_contact)
    if h is None or h > 24 * 7:
        add("forms", "Website forms", "warn", "No sign-up, enquiry or lead for 7 days. Quiet week, or try a form yourself.", last_contact)
    else:
        add("forms", "Website forms", "ok", "Sign-ups, enquiries and leads are arriving.", last_contact)
    last_paid = _latest((o for o in orders if o.get("status") == "paid"), "paid_at")
    add("payments", "Payments", "ok" if last_paid else "warn",
        "Razorpay payments are being confirmed." if last_paid else "No paid order in this period.", last_paid)

    # Connected services
    def service(key, label, data, ok_text, off_text):
        if not data.get("configured"):
            add(key, label, "off", off_text)
        elif data.get("error"):
            add(key, label, "bad", data["error"])
        else:
            add(key, label, "ok", ok_text)
    service("ga4", "Google Analytics", ga, "Visitor numbers are coming in.", "Not connected.")
    if out[-1]["state"] == "ok" and not ga.get("visitors"):
        out[-1].update(state="warn", detail="Connected, but no visitors counted in this period.")
    service("mira", "Mira (ElevenLabs)", mira, "Her conversations are being counted.", "Not connected.")
    service("whatsapp", "WhatsApp (Telnyx)", whatsapp, "Chats are being counted.", "Not connected.")
    if out[-1]["state"] == "ok":
        out[-1]["last"] = whatsapp_last
        if not whatsapp_last:
            out[-1].update(state="warn", detail="Connected, but no chat recorded in this period. Check the Telnyx webhook.")
    return out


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
