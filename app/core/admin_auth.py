"""Admin guard.

Normal way in: a personal admin login. The person signs in with their website email and password,
then types a 6-digit code emailed to them, and receives a signed admin token (X-Admin-Token) that
lasts ADMIN_SESSION_HOURS. Every call re-checks that the account is still on the admin team.

Old way in: the shared secret in X-Admin-Secret. It keeps working only until an owner has signed in
personally once (so Sharan can never be locked out during the switch), or while the emergency
setting ADMIN_SHARED_SECRET_FALLBACK=true is on.

Constant-time comparisons, per-IP failure lockout, and every admin call is logged with who made it.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass
from typing import Annotated, Optional

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.logging_setup import log_event
from app.core.rate_limit import check_key, client_ip
from app.modules.admin.team import Team, get_team

_log = logging.getLogger("admin")
_FAIL_LIMIT = 10
_FAIL_WINDOW = 900
OWNER_ONLY = "Only an owner can do this."


# ---- signed tokens --------------------------------------------------------------------
def _key() -> bytes:
    material = settings.admin_token_secret or settings.supabase_service_role_key or settings.otp_secret
    return hmac.new(material.encode(), b"lifechoices/admin-tokens/v1", hashlib.sha256).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign_token(payload: dict) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    return f"{body}.{_b64(hmac.new(_key(), body.encode(), hashlib.sha256).digest())}"


def read_token(token: str, kind: str, now: Optional[float] = None) -> Optional[dict]:
    """The payload if the signature is right, the kind matches and it has not expired; else None."""
    try:
        body, sig = token.split(".")
        if not hmac.compare_digest(_unb64(sig), hmac.new(_key(), body.encode(), hashlib.sha256).digest()):
            return None
        payload = json.loads(_unb64(body))
    except (ValueError, TypeError):
        return None
    if payload.get("k") != kind or float(payload.get("exp", 0)) <= (now if now is not None else time.time()):
        return None
    return payload


def code_hash(nonce: str, code: str) -> str:
    return hmac.new(_key(), f"code:{nonce}:{code}".encode(), hashlib.sha256).hexdigest()


# ---- the guard ------------------------------------------------------------------------
@dataclass
class AdminIdentity:
    via: str  # "personal" or "shared"
    role: str  # "owner", "admin", or "shared"
    user_id: str = ""
    email: str = ""

    @property
    def is_owner(self) -> bool:
        return self.role == "owner"


def shared_secret_active(team: Team) -> bool:
    if not settings.admin_secret:
        return False
    return settings.admin_shared_secret_fallback or not team.owner_has_signed_in()


def _deny(request: Request, ip: str, reason: str) -> HTTPException:
    check_key(f"admin-fail:{ip}", _FAIL_LIMIT, _FAIL_WINDOW)  # lockout after repeated failures
    log_event(_log, "admin auth failed", {"ip": ip, "path": request.url.path, "reason": reason}, level=logging.WARNING)
    return HTTPException(status.HTTP_403_FORBIDDEN, detail="Forbidden")


async def require_admin(
    request: Request,
    x_admin_token: Annotated[str, Header()] = "",
    x_admin_secret: Annotated[str, Header()] = "",
    team: Team = Depends(get_team),
) -> AdminIdentity:
    ip = client_ip(request)
    if x_admin_token:
        payload = read_token(x_admin_token, "session")
        if not payload:
            raise _deny(request, ip, "bad or expired token")
        member = await run_in_threadpool(team.member, payload["u"])
        if member is None:
            raise _deny(request, ip, "no longer an admin")
        who = AdminIdentity(via="personal", role=member.role, user_id=member.user_id, email=member.email)
    elif x_admin_secret:
        configured = settings.admin_secret
        if not configured or not hmac.compare_digest(x_admin_secret.encode(), configured.encode()):
            raise _deny(request, ip, "bad secret")
        if not await run_in_threadpool(shared_secret_active, team):
            raise _deny(request, ip, "shared secret retired")
        # With the emergency switch on, the shared secret acts as an owner so a lost team can be repaired.
        who = AdminIdentity(via="shared", role="owner" if settings.admin_shared_secret_fallback else "shared")
    else:
        raise _deny(request, ip, "no credentials")
    log_event(_log, "admin call", {"ip": ip, "method": request.method, "path": request.url.path, "admin": who.email or "shared-secret"})
    return who


def require_owner(who: AdminIdentity = Depends(require_admin)) -> AdminIdentity:
    if not who.is_owner:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=OWNER_ONLY)
    return who
