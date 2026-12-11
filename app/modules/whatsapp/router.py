"""POST /webhooks/telnyx: WhatsApp chats (Telnyx coexistence) for the Insights tab (only counts are kept),
and Mira's replies to customers when MIRA_WHATSAPP is on (app/modules/mira)."""

from __future__ import annotations

import json
import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.logging_setup import log_event
from app.core.rate_limit import rate_limit
from app.modules.whatsapp import service
from app.modules.whatsapp.repo import WhatsAppRepo, get_whatsapp_repo

_log = logging.getLogger("whatsapp")
router = APIRouter(tags=["webhooks"])


@router.post("/webhooks/telnyx", dependencies=[Depends(rate_limit("telnyx", 600, 60))])
async def telnyx_webhook(
    request: Request,
    background: BackgroundTasks,
    telnyx_signature_ed25519: Optional[str] = Header(default=None),
    telnyx_timestamp: Optional[str] = Header(default=None),
    repo: WhatsAppRepo = Depends(get_whatsapp_repo),
):
    if not service.configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="WhatsApp is not connected")
    raw = await request.body()
    if not service.verify_signature(raw, telnyx_signature_ed25519 or "", telnyx_timestamp or ""):
        log_event(_log, "telnyx signature rejected", {"bytes": len(raw)}, level=logging.WARNING)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Invalid signature")
    try:
        envelope = json.loads(raw)
        event = service.to_event(envelope)
    except (ValueError, TypeError, AttributeError):
        return {"status": "ignored"}
    if event is None:
        return {"status": "ignored"}
    is_new = await run_in_threadpool(repo.save, event)  # errors -> 500 so Telnyx retries
    if is_new and settings.mira_enabled:
        message = service.customer_text(envelope)
        if message:
            from app.modules.mira.service import safe_handle  # lazy: Mira is optional

            background.add_task(safe_handle, *message)
    return {"status": "ok"}
