"""The WhatsApp reminder one hour before a session (Sharan, 2026-12-30). POST /jobs/reminders runs this every few minutes.

Mira starts this chat herself, so WhatsApp asks for two things: the person agreed to it (the tick box at checkout, or
their yes to Mira), and the message is a template Meta has approved (MIRA_REMINDER_TEMPLATE; the text is TEMPLATE_BODY)."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from fastapi.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.logging_setup import log_event
from app.core.scheduling import TIMEZONE, both_times, slot_start
from app.modules.mira.access import e164
from app.modules.mira.repo import MiraRepo, slot_key
from app.modules.mira.telnyx import SendError, send_template
from app.modules.whatsapp.service import contact_key

_log = logging.getLogger("mira")
AHEAD = timedelta(hours=1)
TOO_LATE = timedelta(minutes=15)  # after a long outage, no reminder at the last moment
# Exactly the text to submit to Meta as a UTILITY template. {{1}} name, {{2}} session, {{3}} time on both clocks.
TEMPLATE_BODY = ("Hi {{1}}, this is Mira from My LifeChoices with a reminder. Your {{2}} with Sharan Ji Baba starts on {{3}}. "
                 "Please reply YES to confirm, or tell me if you need another time.")


def agreed(booking: dict) -> bool:
    return booking["whatsapp_ok"] if booking.get("whatsapp_ok") is not None else bool(booking.get("reminder_ticked"))


def _due(booking: dict, now: datetime) -> bool:
    try:
        left = slot_start(date.fromisoformat(str(booking["booking_date"])), booking["slot"]) - now
    except ValueError:  # an imported booking with a time written another way
        return False
    return TOO_LATE <= left <= AHEAD


async def send_due(repo: MiraRepo, now: datetime | None = None) -> dict:
    stats = {"sent": 0, "failed": 0}
    if not settings.mira_reminders_enabled:
        return stats
    now = now or datetime.now(TIMEZONE)
    days = sorted({now.date().isoformat(), (now + AHEAD).date().isoformat()})
    for b in await run_in_threadpool(repo.bookings_on, days):
        to = e164(b.get("phone") or "")
        if not (to and agreed(b) and _due(b, now)):
            continue
        # confirm() is False when somebody else holds this time; claim() lets only one run send, and only while the time is unchanged.
        if not await run_in_threadpool(repo.confirm, b) or not await run_in_threadpool(repo.claim_reminder, b):
            continue
        values = [" ".join((b.get("name") or "").split()) or "there", b["service_title"],
                  both_times(date.fromisoformat(str(b["booking_date"])), b["slot"], b.get("timezone", ""))]
        try:
            await send_template(to, settings.mira_reminder_template, values, key=f"{b['id']}-{slot_key(b)}")
        except SendError as exc:
            await run_in_threadpool(repo.release_reminder, b)  # the next run tries again
            stats["failed"] += 1
            log_event(_log, "mira reminder not sent", {"booking_id": b["id"], "error": str(exc)}, level=logging.ERROR)
            continue
        stats["sent"] += 1
        text = TEMPLATE_BODY
        for n, v in enumerate(values, 1):
            text = text.replace(f"{{{{{n}}}}}", v)
        contact = contact_key(to)
        if contact:  # so she knows what a "yes" is about
            await run_in_threadpool(repo.add, contact, "assistant", {"text": text})
    if any(stats.values()):
        log_event(_log, "mira reminders", stats)
    return stats
