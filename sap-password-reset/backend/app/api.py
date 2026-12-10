"""HTTP API for the self-service unlock / initial-password flow.

Flow:
  1. POST /challenges                 -> send OTP (generic response)
  2. POST /challenges/{id}/resend     -> resend OTP (cooldown, capped)
  3. POST /challenges/{id}/verify     -> verify OTP, then immediately:
                                           - unlock the SAP user (if locked)
                                           - reset the password to the
                                             configured initial password
                                           - email that password to the user
"""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import APIRouter, HTTPException, Request, status

from .audit import AuditLogger
from .config import Settings
from .notifier import Notifier
from .policy import policy_document
from .rate_limit import SlidingWindowLimiter
from .sap.base import (
    AccountStatus,
    SapClient,
    SapError,
    SapRejected,
)
from .schemas import (
    IdentifyRequest,
    IdentifyResponse,
    PolicyResponse,
    ResendResponse,
    VerifyRequest,
    VerifyResponse,
)
from .security import (
    generate_otp,
    hash_otp,
    mask_email,
    new_salt,
    normalize_user_id,
    utcnow,
    verify_otp,
)
from .store import Challenge, ChallengeStore, new_challenge_id

logger = logging.getLogger("sap_pwdreset")
router = APIRouter()

GENERIC_SENT_MESSAGE = (
    "If the details match a registered SAP account, a verification code has "
    "been sent to the registered email address. It expires in 5 minutes."
)
INVALID_CODE_MESSAGE = "The verification code is incorrect or has expired."


# --------------------------------------------------------------------------
# Dependencies / helpers
# --------------------------------------------------------------------------
def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _limiter(request: Request) -> SlidingWindowLimiter:
    return request.app.state.limiter


def _store(request: Request) -> ChallengeStore:
    return request.app.state.challenges


def _sap(request: Request) -> SapClient:
    return request.app.state.sap


def _notifier(request: Request) -> Notifier:
    return request.app.state.notifier


def _audit(request: Request) -> AuditLogger:
    return request.app.state.audit


def client_ip(request: Request) -> str:
    if _settings(request).trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",", 1)[0].strip()
    return request.client.host if request.client else "unknown"


def _api_error(
    status_code: int,
    code: str,
    message: str,
    *,
    headers: dict[str, str] | None = None,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
        headers=headers,
    )


def _enforce_rate_limit(
    request: Request,
    *,
    key: str,
    limit: int,
    window_seconds: int,
) -> None:
    decision = _limiter(request).check(key, limit, window_seconds)
    if not decision.allowed:
        raise _api_error(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "rate_limited",
            "Too many requests. Please wait a moment and try again.",
            headers={"Retry-After": str(decision.retry_after)},
        )


def _request_reference() -> str:
    return uuid.uuid4().hex[:12].upper()


# --------------------------------------------------------------------------
# Endpoints
# --------------------------------------------------------------------------
@router.get("/policy", response_model=PolicyResponse)
def get_policy(request: Request) -> PolicyResponse:
    return PolicyResponse(**policy_document(_settings(request)))


@router.post(
    "/challenges",
    response_model=IdentifyResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_challenge(payload: IdentifyRequest, request: Request) -> IdentifyResponse:
    cfg = _settings(request)
    ip = client_ip(request)
    client = payload.client
    user_id = normalize_user_id(payload.user_id)

    _enforce_rate_limit(
        request,
        key=f"identify:ip:{ip}",
        limit=cfg.identify_ip_limit,
        window_seconds=cfg.identify_ip_window_seconds,
    )
    _enforce_rate_limit(
        request,
        key=f"identify:user:{client}:{user_id}",
        limit=cfg.identify_user_limit,
        window_seconds=cfg.identify_user_window_seconds,
    )

    client_allowed = cfg.allowed_clients is None or client in cfg.allowed_clients
    sap_user = None
    if client_allowed:
        try:
            sap_user = _sap(request).lookup(client, user_id)
        except SapError:
            # Treat SAP-side lookup failures exactly like "not found" to the user.
            sap_user = None

    if sap_user is not None and payload.employee_id:
        if (sap_user.employee_id or "").upper() != payload.employee_id.upper():
            sap_user = None

    challenge = Challenge(
        id=new_challenge_id(),
        client=client,
        user_id=user_id,
        employee_id=payload.employee_id,
        email=sap_user.email if sap_user else None,
        otp_salt="",
        otp_hash="",
        expires_at=time.time() + cfg.otp_ttl_seconds,
        notification_sent=False,
    )

    dev_otp: str | None = None
    if sap_user is not None and sap_user.email:
        otp = generate_otp()
        challenge.otp_salt = new_salt()
        challenge.otp_hash = hash_otp(otp, challenge.otp_salt, cfg.otp_hmac_secret)
        try:
            challenge.notification_sent = _notifier(request).send_otp(
                email=sap_user.email,
                client=client,
                user_id=user_id,
                otp=otp,
            )
        except Exception:  # noqa: BLE001 - notification must not break the flow
            logger.exception(
                "OTP email failed client=%s user=%s", client, user_id
            )
            challenge.notification_sent = False
        if cfg.expose_dev_otp:
            dev_otp = otp

    _store(request).create(challenge)
    _audit(request).record(
        "challenge_created",
        client=client,
        client_allowed=client_allowed,
        user_id=user_id,
        employee_id=payload.employee_id,
        user_found=sap_user is not None,
        account_status=sap_user.status.value if sap_user else None,
        source_ip=ip,
        notification_status="sent" if challenge.notification_sent else "not_sent",
        failure_category=None if client_allowed else "client_not_allowed",
        request_reference=challenge.id[:12].upper(),
    )

    return IdentifyResponse(
        challenge_id=challenge.id,
        message=GENERIC_SENT_MESSAGE,
        dev_otp=dev_otp,
    )


@router.post("/challenges/{challenge_id}/resend", response_model=ResendResponse)
def resend_otp(challenge_id: str, request: Request) -> ResendResponse:
    cfg = _settings(request)
    ip = client_ip(request)

    _enforce_rate_limit(
        request,
        key=f"resend:ip:{ip}",
        limit=cfg.identify_ip_limit,
        window_seconds=cfg.identify_ip_window_seconds,
    )

    challenge = _store(request).get(challenge_id)
    if challenge is None or challenge.verified:
        raise _api_error(
            status.HTTP_404_NOT_FOUND,
            "challenge_expired",
            "This verification session has expired. Please start again.",
        )

    elapsed = time.time() - challenge.last_sent_at
    if elapsed < cfg.otp_resend_cooldown_seconds:
        retry_after = int(cfg.otp_resend_cooldown_seconds - elapsed) + 1
        raise _api_error(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "resend_cooldown",
            f"Please wait {retry_after} seconds before requesting a new code.",
            headers={"Retry-After": str(retry_after)},
        )
    if challenge.sends >= cfg.otp_max_sends_per_challenge:
        raise _api_error(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "resend_limit",
            "The maximum number of codes has been sent. Please start again later.",
        )

    dev_otp: str | None = None
    if challenge.email:
        otp = generate_otp()
        challenge.otp_salt = new_salt()
        challenge.otp_hash = hash_otp(otp, challenge.otp_salt, cfg.otp_hmac_secret)
        challenge.expires_at = time.time() + cfg.otp_ttl_seconds
        challenge.last_sent_at = time.time()
        challenge.sends += 1
        try:
            challenge.notification_sent = _notifier(request).send_otp(
                email=challenge.email,
                client=challenge.client,
                user_id=challenge.user_id,
                otp=otp,
            )
        except Exception:  # noqa: BLE001
            logger.exception(
                "OTP resend failed client=%s user=%s",
                challenge.client,
                challenge.user_id,
            )
            challenge.notification_sent = False
        if cfg.expose_dev_otp:
            dev_otp = otp

    _audit(request).record(
        "otp_resent",
        client=challenge.client,
        user_id=challenge.user_id,
        source_ip=ip,
        notification_status="sent" if challenge.notification_sent else "not_sent",
        request_reference=challenge.id[:12].upper(),
    )

    return ResendResponse(
        message=GENERIC_SENT_MESSAGE,
        retry_after=cfg.otp_resend_cooldown_seconds,
        dev_otp=dev_otp,
    )


@router.post("/challenges/{challenge_id}/verify", response_model=VerifyResponse)
def verify_challenge(
    challenge_id: str, payload: VerifyRequest, request: Request
) -> VerifyResponse:
    cfg = _settings(request)
    ip = client_ip(request)
    reference = _request_reference()

    _enforce_rate_limit(
        request,
        key=f"verify:ip:{ip}",
        limit=cfg.verify_ip_limit,
        window_seconds=cfg.verify_ip_window_seconds,
    )
    _enforce_rate_limit(
        request,
        key=f"verify:challenge:{challenge_id}",
        limit=cfg.otp_max_attempts + 2,
        window_seconds=cfg.otp_ttl_seconds,
    )

    challenge = _store(request).get(challenge_id)
    if challenge is None:
        raise _api_error(
            status.HTTP_400_BAD_REQUEST, "invalid_code", INVALID_CODE_MESSAGE
        )
    if challenge.verified:
        raise _api_error(
            status.HTTP_400_BAD_REQUEST,
            "code_already_used",
            "This code has already been used. Please start again.",
        )

    challenge.attempts += 1
    if challenge.attempts > cfg.otp_max_attempts:
        _store(request).delete(challenge_id)
        _audit(request).record(
            "otp_locked_out",
            client=challenge.client,
            user_id=challenge.user_id,
            source_ip=ip,
            outcome="blocked",
            failure_category="otp_attempts_exceeded",
            request_reference=challenge.id[:12].upper(),
        )
        raise _api_error(
            status.HTTP_400_BAD_REQUEST,
            "too_many_attempts",
            "Too many incorrect attempts. Please start again.",
        )

    if (
        not challenge.otp_hash
        or not challenge.email
        or not verify_otp(
            payload.otp,
            challenge.otp_salt,
            challenge.otp_hash,
            cfg.otp_hmac_secret,
        )
    ):
        _audit(request).record(
            "otp_verification_failed",
            client=challenge.client,
            user_id=challenge.user_id,
            source_ip=ip,
            outcome="failure",
            failure_category="invalid_otp",
            request_reference=challenge.id[:12].upper(),
        )
        raise _api_error(
            status.HTTP_400_BAD_REQUEST, "invalid_code", INVALID_CODE_MESSAGE
        )

    if cfg.allowed_clients is not None and challenge.client not in cfg.allowed_clients:
        _store(request).delete(challenge_id)
        raise _api_error(
            status.HTTP_400_BAD_REQUEST, "invalid_code", INVALID_CODE_MESSAGE
        )

    try:
        sap_user = _sap(request).lookup(challenge.client, challenge.user_id)
    except SapError as exc:
        _store(request).delete(challenge_id)
        _audit(request).record(
            "sap_lookup_failed",
            client=challenge.client,
            user_id=challenge.user_id,
            source_ip=ip,
            outcome="failure",
            failure_category=exc.category,
            request_reference=reference,
        )
        raise _api_error(
            status.HTTP_502_BAD_GATEWAY, "sap_unavailable", exc.public_message
        ) from None
    if sap_user is None:
        _store(request).delete(challenge_id)
        raise _api_error(
            status.HTTP_400_BAD_REQUEST, "invalid_code", INVALID_CODE_MESSAGE
        )

    # The OTP is single-use: consume it before performing any SAP action.
    challenge.verified = True
    notification_sent = challenge.notification_sent
    _store(request).delete(challenge_id)

    try:
        _sap(request).unlock_and_reset(sap_user, cfg.initial_password)
    except SapRejected as exc:
        _audit(request).record(
            "password_reset_rejected",
            client=sap_user.client,
            user_id=sap_user.user_id,
            employee_id=sap_user.employee_id,
            account_status_before=sap_user.status.value,
            unlock_status="not_performed",
            reset_status="not_performed",
            outcome="failure",
            failure_category=exc.category,
            failure_reason=str(exc),
            source_ip=ip,
            request_reference=reference,
        )
        raise _api_error(status.HTTP_409_CONFLICT, "sap_rejected", str(exc)) from None
    except SapError as exc:
        _audit(request).record(
            "password_reset_failed",
            client=sap_user.client,
            user_id=sap_user.user_id,
            employee_id=sap_user.employee_id,
            account_status_before=sap_user.status.value,
            unlock_status="unknown",
            reset_status="unknown",
            outcome="failure",
            failure_category=exc.category,
            source_ip=ip,
            request_reference=reference,
        )
        raise _api_error(
            status.HTTP_502_BAD_GATEWAY, "sap_error", exc.public_message
        ) from None

    email_sent = False
    masked = mask_email(sap_user.email)
    if sap_user.email:
        try:
            email_sent = _notifier(request).send_initial_password(
                email=sap_user.email,
                client=sap_user.client,
                user_id=sap_user.user_id,
                password=cfg.initial_password,
            )
        except Exception:  # noqa: BLE001 - the reset already happened
            logger.exception(
                "Initial-password email failed client=%s user=%s reference=%s",
                sap_user.client,
                sap_user.user_id,
                reference,
            )
            email_sent = False

    unlocked = sap_user.status is AccountStatus.LOCKED

    if email_sent:
        message = (
            "Your SAP account has been unlocked (if required) and your password "
            f"has been reset. The initial password has been emailed to {masked}. "
            "Sign in and change it immediately."
        )
    else:
        message = (
            "Your SAP password has been reset, but the email could not be sent. "
            f"Contact the IT Helpdesk and quote reference {reference}."
        )

    _audit(request).record(
        "password_reset_completed",
        client=sap_user.client,
        user_id=sap_user.user_id,
        employee_id=sap_user.employee_id,
        account_status_before=sap_user.status.value,
        unlock_status="success" if unlocked else "not_required",
        reset_status="success",
        outcome="success",
        source_ip=ip,
        notification_status="sent" if email_sent else "not_sent",
        request_reference=reference,
    )

    return VerifyResponse(
        message=message,
        reference=reference,
        masked_email=masked,
        account_status=sap_user.status.value,
        unlocked=unlocked,
        email_sent=email_sent,
    )


@router.get("/session/status")
def session_status(request: Request) -> dict[str, str]:
    """Small unauthenticated liveness helper for the UI (no data disclosed)."""
    return {"status": "ok", "time": utcnow().isoformat()}
