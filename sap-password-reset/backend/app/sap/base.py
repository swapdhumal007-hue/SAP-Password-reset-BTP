"""SAP integration contract.

The API layer only ever talks to this interface. Today the app runs with
MockSapClient; a real connector (RFC via Cloud Connector, or the released
S/4HANA user-management OData APIs) implements the same two operations later.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum


class AccountStatus(str, Enum):
    LOCKED = "locked"
    PASSWORD_EXPIRED = "password_expired"
    ACTIVE = "active"


@dataclass(frozen=True)
class SapUser:
    client: str
    user_id: str
    employee_id: str | None
    email: str | None
    status: AccountStatus


class SapError(Exception):
    """Base class for SAP-side failures with a safe, user-facing message."""

    category = "sap_error"
    public_message = (
        "We could not complete the request in SAP. Please try again or contact "
        "the IT Helpdesk."
    )


class SapUserNotFound(SapError):
    category = "user_not_found"
    public_message = (
        "The details provided could not be verified. Check them and try again."
    )


class SapUnavailable(SapError):
    category = "communication_failure"


class SapAuthorizationFailure(SapError):
    category = "authorization_failure"
    public_message = (
        "The service is not authorised to reset this account. Contact the IT Helpdesk."
    )


class SapRejected(SapError):
    category = "sap_rejected"


class SapClient(ABC):
    @abstractmethod
    def lookup(self, client: str, user_id: str) -> SapUser | None:
        """Return the SAP user record for a client, or None when not found."""

    @abstractmethod
    def unlock_and_reset(
        self,
        user: SapUser,
        new_password: str,
    ) -> None:
        """Unlock the account when locked and set the new password.

        Implementations must perform both steps through an approved SAP API or
        RFC-enabled function module. Passwords must never be logged.
        """
