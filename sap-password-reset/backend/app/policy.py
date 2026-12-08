"""Password policy validation, aligned with the configured SAP policy.

The same rules are exposed to the UI through GET /api/v1/policy so the user
gets live feedback. The server is always the source of truth.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .config import Settings

# A very small denylist. In production, point this at the organisation's
# banned-password list (or the SAP profile parameters) instead.
COMMON_PASSWORDS = {
    "password",
    "password1",
    "password123",
    "passw0rd",
    "p@ssw0rd",
    "welcome1",
    "welcome@123",
    "qwerty123",
    "admin123",
    "letmein123",
    "changeme123",
    "india@123",
    "drychem123",
    "sap12345",
    "summer2026",
    "winter2026",
}

_SPECIAL_CHAR = re.compile(r"[^A-Za-z0-9]")
_REPEATED_CHARS = re.compile(r"(.)\1{2,}")


@dataclass(frozen=True)
class Violation:
    code: str
    message: str


def policy_document(settings: Settings) -> dict[str, object]:
    return {
        "min_length": settings.password_min_length,
        "max_length": settings.password_max_length,
        "require_upper": settings.password_require_upper,
        "require_lower": settings.password_require_lower,
        "require_digit": settings.password_require_digit,
        "require_special": settings.password_require_special,
        "disallow_whitespace": True,
        "disallow_user_id": True,
        "disallow_repeats": True,
        "common_password_check": True,
    }


def evaluate_password(
    password: str,
    *,
    settings: Settings,
    user_id: str | None = None,
    employee_id: str | None = None,
) -> list[Violation]:
    violations: list[Violation] = []

    if len(password) < settings.password_min_length:
        violations.append(
            Violation(
                "too_short",
                f"Use at least {settings.password_min_length} characters.",
            )
        )
    if len(password) > settings.password_max_length:
        violations.append(
            Violation(
                "too_long",
                f"Use no more than {settings.password_max_length} characters.",
            )
        )
    if settings.password_require_upper and not any(c.isupper() for c in password):
        violations.append(Violation("missing_upper", "Add an uppercase letter."))
    if settings.password_require_lower and not any(c.islower() for c in password):
        violations.append(Violation("missing_lower", "Add a lowercase letter."))
    if settings.password_require_digit and not any(c.isdigit() for c in password):
        violations.append(Violation("missing_digit", "Add a number."))
    if settings.password_require_special and not _SPECIAL_CHAR.search(password):
        violations.append(Violation("missing_special", "Add a special character."))
    if any(c.isspace() for c in password):
        violations.append(Violation("whitespace", "Do not use spaces."))

    lowered = password.lower()
    for identifier in (user_id, employee_id):
        if identifier and len(identifier) >= 4 and identifier.lower() in lowered:
            violations.append(
                Violation(
                    "contains_user_id",
                    "Do not include your user ID or employee ID in the password.",
                )
            )
            break

    if _REPEATED_CHARS.search(password):
        violations.append(
            Violation(
                "repeated_chars",
                "Do not repeat the same character three or more times in a row.",
            )
        )
    if lowered in COMMON_PASSWORDS:
        violations.append(
            Violation("common_password", "This password is too common. Choose another.")
        )

    # Preserve order, drop duplicates.
    seen: set[str] = set()
    unique: list[Violation] = []
    for violation in violations:
        if violation.code not in seen:
            seen.add(violation.code)
            unique.append(violation)
    return unique
