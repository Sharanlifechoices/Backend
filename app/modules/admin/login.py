"""Personal admin sign-in: website email + password, then a 6-digit code sent to that email.

Nothing is stored for the code: the server hands the browser a signed, 10-minute "challenge" that
holds only a keyed hash of the code. Each challenge allows 5 tries and can be used once.
"""

from __future__ import annotations

import logging
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.core.admin_auth import code_hash, read_token, shared_secret_active, sign_token
from app.core.config import settings
from app.core.email import EmailError, send_email
from app.core.email_templates import admin_code_email
from app.core.logging_setup import log_event
from app.core.rate_limit import check_key, client_ip, rate_limit
from app.modules.admin.team import Team, get_team
from app.modules.auth import backend as be
from app.modules.auth.backend import AuthBackend, get_backend
from app.modules.auth.schemas import LoginRequest

_log = logging.getLogger("admin")
router = APIRouter(prefix="/admin-login", tags=["admin-login"])

CODE_SECONDS = 600
NOT_ADMIN = "This account does not have admin access. Ask the owner to add it in the Team tab."
CODE_EXPIRED = "That code has expired. Please sign in again."
WRONG_CODE = "Incorrect code. Please check the email and try again."
_used: dict[str, float] = {}  # challenge nonce -> expiry (single instance, like the rate limiter)


class VerifyBody(BaseModel):
    challenge: str = Field(min_length=10, max_length=2000)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


def _mask(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:2]}{'*' * max(1, len(name) - 2)}@{domain}"


@router.get("/status")
async def login_status(team: Team = Depends(get_team)):
    """Whether the old shared password still opens the panel (the login screen shows that option only then)."""
    return {"shared_password_active": await run_in_threadpool(shared_secret_active, team)}


@router.post("/start", dependencies=[Depends(rate_limit("admin-login", 20, 900))])
async def start(body: LoginRequest, request: Request, backend: AuthBackend = Depends(get_backend), team: Team = Depends(get_team)):
    check_key(f"admin-login:email:{body.email}", 10, 900)
    try:
        session = await run_in_threadpool(backend.login, body.email, body.password)
    except (be.InvalidCredentials, be.EmailNotVerified):
        log_event(_log, "admin login: wrong password", {"ip": client_ip(request)}, level=logging.WARNING)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Email or password is incorrect.")
    await run_in_threadpool(backend.sign_out, session["access_token"])  # we only needed the password check
    user_id = session["user_id"]
    member = await run_in_threadpool(team.member, user_id)
    if member is None:
        log_event(_log, "admin login: not on the team", {"ip": client_ip(request)}, level=logging.WARNING)
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=NOT_ADMIN)

    check_key(f"admin-code:{user_id}", 5, 900)  # at most 5 code emails per 15 minutes
    code = f"{secrets.randbelow(1_000_000):06d}"
    nonce = secrets.token_urlsafe(12)
    challenge = sign_token({"k": "challenge", "u": user_id, "n": nonce, "h": code_hash(nonce, code), "exp": int(time.time()) + CODE_SECONDS})
    profile = await run_in_threadpool(backend.profile_by_id, user_id) or {}
    subject, html = admin_code_email(profile.get("full_name", ""), code, client_ip(request))
    try:
        await send_email(to=member.email, subject=subject, html=html, kind="otp-admin")
    except EmailError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail="We could not send the code email. Please try again.")
    log_event(_log, "admin login: code sent", {"admin": member.email, "ip": client_ip(request)})
    return {"challenge": challenge, "sent_to": _mask(member.email), "expires_in": CODE_SECONDS}


@router.post("/verify", dependencies=[Depends(rate_limit("admin-login-verify", 30, 900))])
async def verify(body: VerifyBody, request: Request, backend: AuthBackend = Depends(get_backend), team: Team = Depends(get_team)):
    now = time.time()
    payload = read_token(body.challenge, "challenge", now)
    if not payload or payload["n"] in _used:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=CODE_EXPIRED)
    check_key(f"admin-verify:{payload['n']}", 5, CODE_SECONDS)  # 5 tries per code
    if not secrets.compare_digest(payload["h"], code_hash(payload["n"], body.code)):
        log_event(_log, "admin login: wrong code", {"ip": client_ip(request)}, level=logging.WARNING)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=WRONG_CODE)
    for nonce, exp in list(_used.items()):
        if exp <= now:
            _used.pop(nonce, None)
    _used[payload["n"]] = float(payload["exp"])

    team.clear()  # read the role fresh at sign-in
    member = await run_in_threadpool(team.member, payload["u"])
    if member is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=NOT_ADMIN)
    await run_in_threadpool(team.mark_signed_in, member)
    hours = max(1, settings.admin_session_hours)
    token = sign_token({"k": "session", "u": member.user_id, "exp": int(now) + hours * 3600})
    profile = await run_in_threadpool(backend.profile_by_id, member.user_id) or {}
    log_event(_log, "admin signed in", {"admin": member.email, "role": member.role, "ip": client_ip(request)})
    return {
        "token": token, "expires_in": hours * 3600,
        "admin": {"email": member.email, "role": member.role, "name": profile.get("full_name", "")},
    }
