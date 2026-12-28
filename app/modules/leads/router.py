"""Contact Us leads: the floating Contact Us form saves the person here, then opens WhatsApp as before.
The NumberSaySo Guide app (free reading, /free-reading on the website) saves people here too, with form
"numbersayso_app" and a short readable note of what they did (reading type, number, deeper-reading slot).
The Tarot with Baba Ji game (/free-tarot, opened from the logo on /tarot) saves people here with form
"tarot_app" and a short note (their number, birth card and question) when they tick its box for the PDF.
The WizTec page (/wiztec, AI Design Engineer service) saves business enquiries here with form "wiztec"
and a note of the business and what they need, before WhatsApp opens.
The Soulmate Sketch page (/soulmate-sketch, a pencil sketch drawn from the birth date) saves people who
tick its box with form "soulmate_sketch" and a note of their numbers.

Public:  POST  /contact-leads                (website form; needs the contact tick box; Contact Us ones email the team)
Admin:   GET   /admin/contact-leads          (list, filter by status, search, counts)
         PATCH /admin/contact-leads/{id}     (status new/replied/customer/closed, private notes)
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.admin_auth import AdminIdentity, require_admin
from app.core.attribution import Attribution, attribution_fields
from app.core.config import settings
from app.core.email import send_email
from app.core.email_templates import contact_lead_notify_email
from app.core.logging_setup import log_event
from app.core.rate_limit import check_key, rate_limit
from app.modules.enquiries.router import MARKETING_CONSENT_TEXT
from app.modules.leads.followup import APP_ACTIONS
from app.modules.leads.repo import STATUSES, LeadsRepo, get_leads_repo
from app.modules.people.repo import PeopleRepo, get_people_repo, tag_numbers

_log = logging.getLogger("leads")

# Shown next to the required tick box on the Contact Us form; stored with each lead.
CONTACT_LEAD_CONSENT_TEXT = "I agree that My LifeChoices may contact me by email, phone or WhatsApp about my message."
# Shown next to the required tick box in the NumberSaySo Guide app (Frontend tools/build_numbersayso.py).
NUMBERSAYSO_CONSENT_TEXT = ("I agree to share these details with SharanJi Baba, and that My LifeChoices may contact me "
                            "by email, phone or WhatsApp about my reading.")
# Shown next to the required tick box on the WizTec enquiry form (Frontend components/WizTecEnquiry.jsx).
WIZTEC_CONSENT_TEXT = "I agree that WizTec and My LifeChoices may contact me by email, phone or WhatsApp about my enquiry."
# Shown next to the required tick box on the Soulmate Sketch page (Frontend pages/SoulmateSketch.jsx).
SOULMATE_CONSENT_TEXT = ("I agree to share these details with SharanJi Baba, and that My LifeChoices may contact me "
                         "by email, phone or WhatsApp about my soulmate sketch.")
# Shown next to the tick box in the Tarot with Baba Ji game (Frontend tools/build_tarot.py).
TAROT_CONSENT_TEXT = ("I agree to share these details with SharanJi Baba, and that My LifeChoices may contact me "
                      "by email about my tarot reading.")
CONSENT_BY_FORM = {"contact_us": CONTACT_LEAD_CONSENT_TEXT, "numbersayso_app": NUMBERSAYSO_CONSENT_TEXT,
                   "wiztec": WIZTEC_CONSENT_TEXT, "soulmate_sketch": SOULMATE_CONSENT_TEXT, "tarot_app": TAROT_CONSENT_TEXT}

Status = Literal["new", "replied", "customer", "closed"]

public_router = APIRouter(tags=["leads"])
admin_router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin), Depends(rate_limit("admin", 300, 60))])


class AppDetails(BaseModel):
    """What the person did in the NumberSaySo Guide app. Short, plain values only."""
    action: Literal["pdf", "whatsapp", "deep_reading"] = "pdf"
    mode: Literal["quick", "deep"] = "quick"
    number: Optional[int] = Field(None, ge=1, le=9)
    country: str = Field("", max_length=60)
    birth_time: str = Field("", max_length=10)
    birth_place: str = Field("", max_length=120)
    preferred_slot: str = Field("", max_length=80)
    twin: Optional[bool] = None  # "Are you a twin?" (optional; twins differ by birth time, Sharan 2026-12-23)

    @field_validator("country", "birth_time", "birth_place", "preferred_slot", mode="before")
    @classmethod
    def _strip(cls, v):
        return " ".join(v.split()) if isinstance(v, str) else v

    def note(self) -> str:
        parts = [f"From the NumberSaySo app: {'5-minute deeper' if self.mode == 'deep' else 'quick'} reading"]
        if self.number:
            parts.append(f"number {self.number}")
        parts.append(APP_ACTIONS[self.action])
        if self.preferred_slot:
            parts.append(f"preferred slot {self.preferred_slot}")
        if self.country:
            parts.append(f"country {self.country}")
        if self.birth_time:
            parts.append(f"born at {self.birth_time}")
        if self.birth_place:
            parts.append(f"in {self.birth_place}")
        if self.twin is not None:
            parts.append(f"twin: {'yes' if self.twin else 'no'}")
        return ", ".join(parts) + "."


class WizTecDetails(BaseModel):
    """A WizTec business enquiry: the business and, optionally, what they would like built."""
    business: str = Field("", max_length=120)
    need: str = Field("", max_length=500)

    @field_validator("business", "need", mode="before")
    @classmethod
    def _strip(cls, v):
        return " ".join(v.split()) if isinstance(v, str) else v

    def note(self) -> str:
        parts = ["From the WizTec page"]
        if self.business:
            parts.append(f"business: {self.business}")
        if self.need:
            parts.append(f"needs: {self.need}")
        return ". ".join(parts) + "."


class SketchDetails(BaseModel):
    """What the person saw on the Soulmate Sketch page. Numbers only; no photo ever reaches the server."""
    number: Optional[int] = Field(None, ge=1, le=9)
    soulmate_number: Optional[int] = Field(None, ge=1, le=9)
    drawn_to: Literal["man", "woman", "any", ""] = ""

    def note(self) -> str:
        parts = ["From the Soulmate Sketch page"]
        if self.number:
            parts.append(f"their number {self.number}")
        if self.soulmate_number:
            parts.append(f"soulmate number {self.soulmate_number}")
        if self.drawn_to:
            parts.append({"man": "drawn to a man", "woman": "drawn to a woman", "any": "chose surprise me"}[self.drawn_to])
        return ", ".join(parts) + "."


class TarotDetails(BaseModel):
    """What the person did in the Tarot with Baba Ji game. Short, plain values only."""
    action: Literal["pdf"] = "pdf"
    number: Optional[int] = Field(None, ge=1, le=9)
    birth_card: Optional[int] = Field(None, ge=0, le=21)
    birth_time: str = Field("", pattern=r"^$|^([01]?\d|2[0-3]):[0-5]\d$")  # hh:mm, optional
    twin: Optional[bool] = None  # "Are you a twin?" (optional; twins differ by birth time, Sharan 2026-12-23)
    question: str = Field("", max_length=200)

    @field_validator("question", mode="before")
    @classmethod
    def _strip(cls, v):
        return " ".join(v.split())[:200] if isinstance(v, str) else v

    @field_validator("birth_time", mode="before")
    @classmethod
    def _strip_time(cls, v):
        return v.strip() if isinstance(v, str) else v

    def note(self) -> str:
        parts = ["From the Tarot with Baba Ji game: downloaded the reading PDF"]
        if self.number:
            parts.append(f"number {self.number}")
        if self.birth_card is not None:
            parts.append(f"birth card {self.birth_card}")
        if self.birth_time:
            parts.append(f"born at {self.birth_time}")
        if self.twin is not None:
            parts.append(f"twin: {'yes' if self.twin else 'no'}")
        if self.question:
            parts.append(f"question: {self.question}")
        return ", ".join(parts) + "."


class ContactLead(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    phone: str = Field("", max_length=40)
    dob: Optional[date] = None
    contact_consent: bool
    marketing_consent: bool = False
    company: str = Field("", max_length=200)  # hidden honeypot field
    form: Literal["contact_us", "numbersayso_app", "wiztec", "tarot_app", "soulmate_sketch"] = "contact_us"
    details: Optional[AppDetails] = None  # NumberSaySo app only
    wiztec: Optional[WizTecDetails] = None  # WizTec page only
    tarot: Optional[TarotDetails] = None  # Tarot with Baba Ji game only
    sketch: Optional[SketchDetails] = None  # Soulmate Sketch page only
    attribution: Optional[Attribution] = None

    @field_validator("name", "phone", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("dob", mode="before")
    @classmethod
    def _empty_dob(cls, v):
        return v or None

    @field_validator("dob")
    @classmethod
    def _sane_dob(cls, v: Optional[date]) -> Optional[date]:
        if v and not (date(1900, 1, 1) <= v <= date.today()):
            raise ValueError("Please check the date of birth")
        return v

    @field_validator("contact_consent")
    @classmethod
    def _must_agree(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Please tick the box so we can reply to you")
        return v


class LeadUpdate(BaseModel):
    status: Optional[Status] = None
    admin_notes: Optional[str] = Field(None, max_length=5000)


async def _notify_team(lead: dict) -> None:
    """Background task: email the team (same list as retreat enquiries). A failure never loses the lead."""
    recipients = settings.retreat_notify_list
    if not recipients:
        return
    try:
        subject, html = contact_lead_notify_email(lead, f"{settings.frontend_url}/secretadmin?tab=leads")
        for to in recipients:
            await send_email(to=to, subject=subject, html=html, kind="contact-lead-notify", reply_to=lead.get("email") or None)
    except Exception as exc:
        log_event(_log, "contact lead team notification failed", {"lead_id": lead.get("id"), "error": type(exc).__name__}, level=logging.ERROR)


@public_router.post("/contact-leads", status_code=201, dependencies=[Depends(rate_limit("contact-lead", 10, 3600))])
async def submit_lead(body: ContactLead, background: BackgroundTasks, repo: LeadsRepo = Depends(get_leads_repo)):
    if body.company:
        log_event(_log, "contact lead honeypot", {})
        return {"received": True}
    check_key(f"contact-lead:email:{body.email.lower()}", 5, 3600)
    row = {
        "name": body.name, "email": body.email.lower(), "phone": body.phone, "dob": body.dob.isoformat() if body.dob else None,
        "form": body.form, "contact_consent": True, "marketing_consent": body.marketing_consent,
        "consent_text": CONSENT_BY_FORM[body.form] + (" " + MARKETING_CONSENT_TEXT if body.marketing_consent else ""),
        **attribution_fields(body.attribution),
    }
    if body.form == "numbersayso_app":
        row["admin_notes"] = (body.details or AppDetails()).note()
    elif body.form == "wiztec":
        row["admin_notes"] = (body.wiztec or WizTecDetails()).note()
    elif body.form == "tarot_app":
        row["admin_notes"] = (body.tarot or TarotDetails()).note()
    elif body.form == "soulmate_sketch":
        row["admin_notes"] = (body.sketch or SketchDetails()).note()
    lead = await run_in_threadpool(repo.create, row)
    log_event(_log, "contact lead received", {"lead_id": lead["id"], "form": body.form, "channel": row.get("channel", "")})
    if body.form == "contact_us":  # free reading app leads stay in the admin panel only (Sharan, 2026-12-06)
        background.add_task(_notify_team, lead)
    return {"received": True, "id": lead["id"]}


@admin_router.get("/contact-leads")
async def list_leads(
    status_filter: Optional[Status] = Query(None, alias="status"), q: str = "",
    limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
    repo: LeadsRepo = Depends(get_leads_repo), people: PeopleRepo = Depends(get_people_repo),
):
    rows, total = await run_in_threadpool(repo.list, status_filter, q, limit, offset)
    counts = await run_in_threadpool(repo.counts)
    return {"leads": await run_in_threadpool(tag_numbers, rows, people), "total": total, "counts": counts, "statuses": list(STATUSES)}


@admin_router.patch("/contact-leads/{lead_id}")
async def update_lead(
    lead_id: str, body: LeadUpdate, who: AdminIdentity = Depends(require_admin), repo: LeadsRepo = Depends(get_leads_repo),
):
    changes: dict = {}
    if body.admin_notes is not None:
        changes["admin_notes"] = body.admin_notes.strip()
    if body.status is not None:
        changes.update(status=body.status, status_changed_at=datetime.now(timezone.utc).isoformat(),
                       status_changed_by=who.email or "shared-secret")
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Nothing to change")
    row = await run_in_threadpool(repo.update, lead_id, changes)
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Lead not found")
    return row
