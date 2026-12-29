"""The People tab: one card per person, matched by email (read-only).

GET /admin/people        list with number 1-9, status, waiting flag; filter by status, number or search
GET /admin/people/card   one person and their whole timeline

Status and notes are changed on the original records (PATCH /admin/contact-leads, /admin/retreat-enquiries).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool

from app.core.admin_auth import require_admin
from app.core.rate_limit import rate_limit
from app.modules.insights.service import EMAIL_LABELS
from app.modules.people import service
from app.modules.people.repo import PeopleRepo, get_people_repo

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin), Depends(rate_limit("admin", 300, 60))])
KEY = r"^([^@\s]+@[^@\s]+|(leads|enquiries|orders):[0-9A-Za-z-]+)$"


@router.get("/people")
async def list_people(
    status_filter: Optional[Literal["waiting", "new", "replied", "customer", "closed"]] = Query(None, alias="status"),
    number: Optional[int] = Query(None, ge=1, le=9), q: str = Query("", max_length=100),
    limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
    repo: PeopleRepo = Depends(get_people_repo),
):
    people = service.build_people(await run_in_threadpool(repo.everyone), datetime.now(timezone.utc))
    found, counts = service.select(people, status_filter, number, q)
    return {"people": found[offset:offset + limit], "total": len(found), "counts": counts}


@router.get("/people/card")
async def person_card(key: str = Query(max_length=320, pattern=KEY), repo: PeopleRepo = Depends(get_people_repo)):
    key = key.lower()
    rows = await run_in_threadpool(repo.person, key)
    main = {k: rows[k] for k in ("profiles", "leads", "enquiries", "orders")}
    if not any(main.values()):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Person not found")
    now = datetime.now(timezone.utc)
    return {"person": service.build_person(key, main, now), "timeline": service.timeline(rows, EMAIL_LABELS, now)}
