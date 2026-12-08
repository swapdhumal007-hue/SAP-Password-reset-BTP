"""Request/response models.

Password fields use repr=False so they never appear in debug output, and are
deliberately not length-constrained here: Pydantic validation errors echo the
invalid input, which would leak the password into a 422 response.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

_USER_ID_PATTERN = re.compile(r"^[A-Za-z0-9._@-]+$")


class IdentifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client: str = Field(min_length=3, max_length=3, pattern=r"^\d{3}$")
    user_id: str = Field(min_length=1, max_length=40)
    employee_id: str | None = Field(default=None, max_length=40)

    @field_validator("client", mode="before")
    @classmethod
    def _clean_client(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("user_id")
    @classmethod
    def _clean_user_id(cls, value: str) -> str:
        value = value.strip()
        if not _USER_ID_PATTERN.match(value):
            raise ValueError("User ID contains unsupported characters.")
        return value

    @field_validator("employee_id")
    @classmethod
    def _clean_employee_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if not _USER_ID_PATTERN.match(value):
            raise ValueError("Employee ID contains unsupported characters.")
        return value


class IdentifyResponse(BaseModel):
    challenge_id: str
    message: str
    dev_otp: str | None = None


class VerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class VerifyResponse(BaseModel):
    message: str
    reference: str
    masked_email: str
    account_status: str
    unlocked: bool
    email_sent: bool


class ResendResponse(BaseModel):
    message: str
    retry_after: int
    dev_otp: str | None = None


class PolicyResponse(BaseModel):
    min_length: int
    max_length: int
    require_upper: bool
    require_lower: bool
    require_digit: bool
    require_special: bool
    disallow_whitespace: bool
    disallow_user_id: bool
    disallow_repeats: bool
    common_password_check: bool
