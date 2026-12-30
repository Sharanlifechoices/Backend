"""GET /mira/whatsapp: the "Ask Mira" address for the booking pages, or "" while she is switched off."""

from __future__ import annotations

from fastapi import APIRouter

from app.modules.mira.access import start_link

router = APIRouter(tags=["mira"])


@router.get("/mira/whatsapp")
async def mira_whatsapp() -> dict:
    return {"url": start_link()}
