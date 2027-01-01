"""Auth endpoints: OTP signup, login/refresh/logout, OTP password reset, profile."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool

from app.core.attribution import attribution_fields
from app.core.config import settings
from app.core.email import EmailError, send_email
from app.core.email_templates import otp_email, welcome_email
from app.core.languages import remember_lang
from app.core.logging_setup import log_event
from app.core.rate_limit import check_key, rate_limit
from app.core.supabase_client import get_service_client
from app.modules.auth import backend as be
from app.modules.auth.backend import AuthBackend, get_backend
from app.modules.auth.dependencies import CurrentUser, get_current_user
from app.modules.auth.otp import OtpCooldown, OtpError, OtpService, SupabaseOtpStore
from app.modules.orders.repo import OrdersRepo, get_orders_repo
from app.modules.auth.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdate,
    RefreshRequest,
    ResendOtpRequest,
    ResetPasswordRequest,
    SignUpRequest,
    VerifyOtpRequest,
)

_log = logging.getLogger("auth")
router = APIRouter(prefix="/auth", tags=["auth"])
me_router = APIRouter(prefix="/me", tags=["profile"])

_OTP_MESSAGES = {
    "invalid_or_expired": "That code has expired or is not valid. Request a new one.",
    "invalid_code": "Incorrect code. Please try again.",
    "too_many_attempts": "Too many incorrect attempts. Request a new code.",
}


def get_otp_service() -> OtpService:
    return OtpService(SupabaseOtpStore(get_service_client()))


async def _send_otp(otp: OtpService, email: str, name: str, purpose: str, lang: str) -> None:
    """Issue a code and email it. Cooldown -> 429; email failure -> 502."""
    try:
        code = await run_in_threadpool(otp.issue, email, purpose)
    except OtpCooldown as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {exc.retry_after}s before requesting another code.",
            headers={"Retry-After": str(exc.retry_after)},
        )
    subject, html = otp_email(name, code, purpose, lang)
    try:
        await send_email(to=email, subject=subject, html=html, kind=f"otp-{purpose}")
    except EmailError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail="We could not send the email. Please try again.")


def _raise_otp(exc: OtpError) -> None:
    raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=_OTP_MESSAGES.get(exc.kind, "Invalid code"))


async def _link_guest_orders(orders: OrdersRepo, user_id: str, email: str) -> None:
    """Attach purchases made as a guest (or migrated from the old site). The email must be proven first; never blocks."""
    try:
        linked = await run_in_threadpool(orders.link_guest_orders, user_id, email)
        if linked:
            log_event(_log, "guest orders linked", {"user_id": user_id, "count": linked})
    except Exception:
        log_event(_log, "guest order linking failed (ignored)", {"user_id": user_id}, level=logging.ERROR)


# --- signup -----------------------------------------------------------------------------
@router.post("/signup", status_code=202, dependencies=[Depends(rate_limit("signup", 10, 3600))])
async def signup(
    body: SignUpRequest, backend: AuthBackend = Depends(get_backend), otp: OtpService = Depends(get_otp_service)
):
    check_key(f"signup:email:{body.email}", 5, 3600)
    meta = {"full_name": body.full_name, "phone": body.phone, "dob": body.dob.isoformat()}

    existing = await run_in_threadpool(backend.profile_by_email, body.email)
    if existing:
        if await run_in_threadpool(backend.is_confirmed, existing["user_id"]):
            raise HTTPException(status.HTTP_409_CONFLICT, detail="An account with this email already exists. Please sign in.")
        # Unverified earlier attempt: refresh the pending account and issue a new code.
        await run_in_threadpool(backend.update_pending_user, existing["user_id"], body.password, meta)
        user_id = existing["user_id"]
    else:
        try:
            user_id = await run_in_threadpool(backend.create_unconfirmed_user, body.email, body.password, meta)
        except be.DuplicateUser:
            raise HTTPException(status.HTTP_409_CONFLICT, detail="An account with this email already exists. Please sign in.")

    fields = remember_lang(attribution_fields(body.attribution), body.lang)
    if fields and user_id:
        try:  # nice to have for the Insights tab; never blocks a sign-up (e.g. before migration 0018)
            await run_in_threadpool(backend.set_first_attribution, user_id, fields)
        except Exception as exc:
            log_event(_log, "signup attribution not saved (ignored)", {"error": type(exc).__name__}, level=logging.WARNING)

    await _send_otp(otp, body.email, body.full_name, "signup", body.lang)
    return {"message": "Verification code sent", "email": body.email, "resend_after": settings.otp_resend_cooldown_seconds}


@router.post("/resend-otp", status_code=202, dependencies=[Depends(rate_limit("resend-otp", 10, 3600))])
async def resend_otp(
    body: ResendOtpRequest, backend: AuthBackend = Depends(get_backend), otp: OtpService = Depends(get_otp_service)
):
    check_key(f"resend:email:{body.email}", 5, 3600)
    profile = await run_in_threadpool(backend.profile_by_email, body.email)
    # Generic response whether or not a pending account exists (no enumeration).
    if profile and not await run_in_threadpool(backend.is_confirmed, profile["user_id"]):
        await _send_otp(otp, body.email, profile.get("full_name", ""), "signup", body.lang)
    return {"message": "If a pending signup exists for this email, a new code has been sent"}


@router.post("/verify-otp", dependencies=[Depends(rate_limit("verify-otp", 20, 900))])
async def verify_otp(
    body: VerifyOtpRequest, backend: AuthBackend = Depends(get_backend), otp: OtpService = Depends(get_otp_service),
    orders: OrdersRepo = Depends(get_orders_repo),
):
    profile = await run_in_threadpool(backend.profile_by_email, body.email)
    try:
        await run_in_threadpool(otp.verify, body.email, "signup", body.code)
    except OtpError as exc:
        _raise_otp(exc)
    if not profile:  # code verified but account vanished (e.g. cleaned up): treat as expired
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=_OTP_MESSAGES["invalid_or_expired"])

    await run_in_threadpool(backend.confirm_email, profile["user_id"])
    await _link_guest_orders(orders, profile["user_id"], body.email)
    try:
        subject, html = welcome_email(profile.get("full_name", ""), body.lang)
        await send_email(to=body.email, subject=subject, html=html, kind="welcome")
    except EmailError:
        log_event(_log, "welcome email failed (ignored)", {"email": body.email}, level=logging.WARNING)
    return {"verified": True}


# --- login / session --------------------------------------------------------------------
@router.post("/login", dependencies=[Depends(rate_limit("login", 30, 900))])
async def login(
    body: LoginRequest, backend: AuthBackend = Depends(get_backend), orders: OrdersRepo = Depends(get_orders_repo),
):
    check_key(f"login:email:{body.email}", 10, 900)
    try:
        session = await run_in_threadpool(backend.login, body.email, body.password)
    except be.EmailNotVerified:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="email_not_verified")
    except be.InvalidCredentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    user_id = session.pop("user_id")
    await _link_guest_orders(orders, user_id, body.email)  # an account holder may have bought without signing in
    profile = await run_in_threadpool(backend.profile_by_id, user_id)
    return {**session, "user": _public_profile(profile)}


@router.post("/refresh", dependencies=[Depends(rate_limit("refresh", 60, 900))])
async def refresh(body: RefreshRequest, backend: AuthBackend = Depends(get_backend)):
    try:
        return await run_in_threadpool(backend.refresh, body.refresh_token)
    except be.InvalidRefreshToken:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.")


@router.post("/logout", status_code=204)
async def logout(user: CurrentUser = Depends(get_current_user), backend: AuthBackend = Depends(get_backend)):
    await run_in_threadpool(backend.sign_out, user.access_token)


# --- password reset ---------------------------------------------------------------------
@router.post("/forgot-password", status_code=202, dependencies=[Depends(rate_limit("forgot", 10, 3600))])
async def forgot_password(
    body: ForgotPasswordRequest, backend: AuthBackend = Depends(get_backend), otp: OtpService = Depends(get_otp_service)
):
    check_key(f"forgot:email:{body.email}", 5, 3600)
    profile = await run_in_threadpool(backend.profile_by_email, body.email)
    if not profile or not await run_in_threadpool(backend.is_confirmed, profile["user_id"]):
        # Deliberately explicit (signup already reveals registered emails); rate limits above still apply.
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail="We couldn't find an account with this email. Check the spelling or create an account.",
        )
    await _send_otp(otp, body.email, profile.get("full_name", ""), "reset", body.lang)  # cooldown (429) / send failure (502) reach the user
    return {"message": "A reset code has been sent to your email."}


@router.post("/reset-password", dependencies=[Depends(rate_limit("reset", 20, 900))])
async def reset_password(
    body: ResetPasswordRequest, backend: AuthBackend = Depends(get_backend), otp: OtpService = Depends(get_otp_service)
):
    try:
        await run_in_threadpool(otp.verify, body.email, "reset", body.code)
    except OtpError as exc:
        _raise_otp(exc)
    profile = await run_in_threadpool(backend.profile_by_email, body.email)
    if not profile:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=_OTP_MESSAGES["invalid_or_expired"])
    await run_in_threadpool(backend.set_password, profile["user_id"], body.new_password)
    return {"message": "Password updated. You can now sign in."}


# --- profile ----------------------------------------------------------------------------
def _public_profile(profile: dict | None) -> dict:
    profile = profile or {}
    return {
        "id": profile.get("user_id"),
        "email": profile.get("email"),
        "full_name": profile.get("full_name", ""),
        "phone": profile.get("phone", ""),
        "dob": profile.get("dob"),
        "is_unsubscribed": bool(profile.get("is_unsubscribed", False)),
    }


@me_router.get("")
async def get_me(user: CurrentUser = Depends(get_current_user), backend: AuthBackend = Depends(get_backend)):
    profile = await run_in_threadpool(backend.profile_by_id, user.id)
    if not profile:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return _public_profile(profile)


@me_router.patch("")
async def update_me(
    body: ProfileUpdate, user: CurrentUser = Depends(get_current_user), backend: AuthBackend = Depends(get_backend)
):
    fields = body.model_dump(exclude_none=True)
    if not fields:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Nothing to update")
    return _public_profile(await run_in_threadpool(backend.update_profile, user.id, fields))
