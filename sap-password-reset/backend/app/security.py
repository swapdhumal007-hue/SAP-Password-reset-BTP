"""Cryptographic helpers: OTP generation/hashing and email masking."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timezone

OTP_DIGITS = 6
OTP_PBKDF2_ITERATIONS = 120_000


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def normalize_user_id(value: str) -> str:
    return value.strip().upper()


def generate_otp() -> str:
    return f"{secrets.randbelow(10 ** OTP_DIGITS):0{OTP_DIGITS}d}"


def new_salt() -> str:
    return secrets.token_hex(16)


def hash_otp(otp: str, salt: str, secret: str) -> str:
    """PBKDF2 hash of the OTP. The plaintext code is never persisted."""
    return hashlib.pbkdf2_hmac(
        "sha256",
        f"{salt}:{otp}".encode("utf-8"),
        secret.encode("utf-8"),
        OTP_PBKDF2_ITERATIONS,
    ).hex()


def verify_otp(otp: str, salt: str, expected_hash: str, secret: str) -> bool:
    candidate = hash_otp(otp, salt, secret)
    return hmac.compare_digest(candidate, expected_hash)


def mask_email(email: str | None) -> str:
    """jdoe@example.com -> j***@example.com"""
    if not email or "@" not in email:
        return "the email registered in SAP"
    local, domain = email.split("@", 1)
    if not local:
        return f"***@{domain}"
    return f"{local[0]}***@{domain}"
