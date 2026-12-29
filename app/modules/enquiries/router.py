"""Retreat enquiries: the public website form plus the admin CRM view.

Public:  POST /retreat-enquiries            (website form; sends a thank-you and tells the team)
Admin:   GET  /admin/retreat-enquiries       (list, filter by status, search)
         POST /admin/retreat-enquiries       (log a WhatsApp / email / phone enquiry by hand; no emails by default)
         GET/PATCH /admin/retreat-enquiries/{id}   (status new/replied/booked/closed, private notes)

The admin POST is also the entry point for Mira and Make.com later (same fields, `source` = mira / make).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.core.admin_auth import AdminIdentity, require_admin
from app.core.attribution import Attribution, attribution_fields
from app.core.config import settings
from app.core.email import send_email
from app.core.email_templates import retreat_ack_email, retreat_notify_email
from app.core.logging_setup import log_event
from app.core.meta_events import MetaContext, queue_lead
from app.core.rate_limit import check_key, rate_limit
from app.modules.enquiries.repo import STATUSES, EnquiriesRepo, get_enquiries_repo
from app.modules.people.repo import PeopleRepo, get_people_repo, tag_numbers

_log = logging.getLogger("enquiries")

# Shown next to the required tick box on the website; stored with each enquiry so we know what was agreed.
CONTACT_CONSENT_TEXT = "I agree that My LifeChoices may contact me by email, phone or WhatsApp about this enquiry."
MARKETING_CONSENT_TEXT = "Also send me occasional news about retreats, books and events. I can unsubscribe at any time."

Status = Literal["new", "replied", "booked", "closed"]
Source = Literal["website", "whatsapp", "email", "phone", "mira", "make", "other"]
Room = Literal["", "twin", "private", "unsure"]

public_router = APIRouter(tags=["enquiries"])
admin_router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin), Depends(rate_limit("admin", 300, 60))])


def _clean(v):
    return v.strip() if isinstance(v, str) else v


class EnquiryFields(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: Optional[EmailStr] = None
    phone: str = Field("", max_length=40)
    country: str = Field("", max_length=80)
    language: str = Field("", max_length=20)
    preferred_dates: str = Field("", max_length=120)
    guests: Optional[int] = Field(None, ge=1, le=50)
    room: Room = ""
    message: str = Field("", max_length=3000)
    marketing_consent: bool = False

    @field_validator("name", "phone", "country", "language", "preferred_dates", "message", mode="before")
    @classmethod
    def _strip(cls, v):
        return _clean(v)

    @field_validator("email", mode="before")
    @classmethod
    def _empty_email(cls, v):
        v = _clean(v)
        return v or None

    def row(self) -> dict:
        d = self.model_dump(include=set(EnquiryFields.model_fields))
        d["email"] = (d["email"] or "").lower()
        return d


class WebsiteEnquiry(EnquiryFields):
    email: EmailStr  # the website form always needs an email for the thank-you
    contact_consent: bool
    company: str = Field("", max_length=200)  # hidden honeypot field: real people leave it empty
    attribution: Optional[Attribution] = None  # where they first came from (no personal details)
    meta: Optional[MetaContext] = None  # only after a yes to advertising cookies

    @field_validator("contact_consent")
    @classmethod
    def _must_agree(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Please tick the box so we can reply to you")
        return v


class ManualEnquiry(EnquiryFields):
    source: Source = "whatsapp"
    status: Status = "new"
    admin_notes: str = Field("", max_length=5000)
    send_acknowledgement: bool = False  # off by default: someone who messaged on WhatsApp may not expect an email

    @model_validator(mode="after")
    def _reachable(self):
        if not self.email and not self.phone:
            raise ValueError("Add an email or a phone number")
        if self.send_acknowledgement and not self.email:
            raise ValueError("Add an email to send the thank-you")
        return self


class EnquiryUpdate(BaseModel):
    status: Optional[Status] = None
    admin_notes: Optional[str] = Field(None, max_length=5000)


def _admin_url() -> str:
    return f"{settings.frontend_url}/secretadmin?tab=enquiries"


async def _send_emails(repo: EnquiriesRepo, enquiry: dict, acknowledge: bool) -> None:
    """Background task. An email problem never loses the enquiry: it is already saved."""
    if acknowledge and enquiry.get("email"):
        try:
            subject, html = retreat_ack_email(enquiry)
            await send_email(to=enquiry["email"], subject=subject, html=html, kind="retreat-ack")
            await run_in_threadpool(repo.mark, enquiry["id"], "acknowledged_at")
        except Exception as exc:
            log_event(_log, "retreat thank-you email failed", {"enquiry_id": enquiry["id"], "error": type(exc).__name__}, level=logging.ERROR)
    recipients = settings.retreat_notify_list
    if not recipients:
        return
    try:
        subject, html = retreat_notify_email(enquiry, _admin_url())
        for to in recipients:
            await send_email(to=to, subject=subject, html=html, kind="retreat-notify", reply_to=enquiry.get("email") or None)
        await run_in_threadpool(repo.mark, enquiry["id"], "notified_at")
    except Exception as exc:
        log_event(_log, "retreat team notification failed", {"enquiry_id": enquiry["id"], "error": type(exc).__name__}, level=logging.ERROR)


# ---- public -------------------------------------------------------------------------------
@public_router.post("/retreat-enquiries", status_code=201, dependencies=[Depends(rate_limit("retreat-enquiry", 5, 3600))])
async def submit_enquiry(
    body: WebsiteEnquiry, background: BackgroundTasks, repo: EnquiriesRepo = Depends(get_enquiries_repo), user_agent: str = Header(""),
):
    if body.company:  # a bot filled the hidden field: pretend it worked, save nothing
        log_event(_log, "retreat enquiry honeypot", {})
        return {"received": True}
    check_key(f"retreat-enquiry:email:{body.email.lower()}", 3, 3600)
    row = {**body.row(), "source": "website", "contact_consent": True,
           "consent_text": CONTACT_CONSENT_TEXT + (" " + MARKETING_CONSENT_TEXT if body.marketing_consent else ""),
           **attribution_fields(body.attribution)}
    enquiry = await run_in_threadpool(repo.create, row)
    log_event(_log, "retreat enquiry received", {"enquiry_id": enquiry["id"], "source": "website"})
    background.add_task(_send_emails, repo, enquiry, True)
    queue_lead(background, body.meta, "retreat", user_agent)
    return {"received": True, "id": enquiry["id"]}


# ---- admin --------------------------------------------------------------------------------
@admin_router.get("/retreat-enquiries")
async def list_enquiries(
    status_filter: Optional[Status] = Query(None, alias="status"), q: str = "",
    limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
    repo: EnquiriesRepo = Depends(get_enquiries_repo), people: PeopleRepo = Depends(get_people_repo),
):
    rows, total = await run_in_threadpool(repo.list, status_filter, q, limit, offset)
    counts = await run_in_threadpool(repo.counts)
    return {"enquiries": await run_in_threadpool(tag_numbers, rows, people), "total": total, "counts": counts, "statuses": list(STATUSES)}


@admin_router.post("/retreat-enquiries", status_code=201)
async def add_enquiry(
    body: ManualEnquiry, background: BackgroundTasks,
    who: AdminIdentity = Depends(require_admin), repo: EnquiriesRepo = Depends(get_enquiries_repo),
):
    by = who.email or "shared-secret"
    row = {**body.row(), "source": body.source, "status": body.status, "admin_notes": body.admin_notes,
           # They contacted us first, so replying about their own enquiry is expected. News stays opt-in.
           "contact_consent": True, "consent_text": f"Enquiry made by {body.source}; logged by {by}.",
           "status_changed_by": by}
    enquiry = await run_in_threadpool(repo.create, row)
    log_event(_log, "retreat enquiry logged", {"enquiry_id": enquiry["id"], "source": body.source, "by": by})
    if body.send_acknowledgement:
        background.add_task(_send_emails, repo, enquiry, True)
    return enquiry


@admin_router.get("/retreat-enquiries/{enquiry_id}")
async def get_enquiry(enquiry_id: str, repo: EnquiriesRepo = Depends(get_enquiries_repo)):
    row = await run_in_threadpool(repo.get, enquiry_id)
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Enquiry not found")
    return row


@admin_router.patch("/retreat-enquiries/{enquiry_id}")
async def update_enquiry(
    enquiry_id: str, body: EnquiryUpdate,
    who: AdminIdentity = Depends(require_admin), repo: EnquiriesRepo = Depends(get_enquiries_repo),
):
    changes: dict = {}
    if body.admin_notes is not None:
        changes["admin_notes"] = body.admin_notes.strip()
    if body.status is not None:
        changes.update(status=body.status, status_changed_at=datetime.now(timezone.utc).isoformat(),
                       status_changed_by=who.email or "shared-secret")
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Nothing to change")
    row = await run_in_threadpool(repo.update, enquiry_id, changes)
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Enquiry not found")
    log_event(_log, "retreat enquiry updated", {"enquiry_id": enquiry_id, "status": body.status, "by": who.email or "shared-secret"})
    return row
