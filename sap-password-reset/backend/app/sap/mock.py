"""Mock SAP client for local development and demos.

Behaviour is deterministic so the UI can be tested against every branch:

  10001  locked                 -> unlock + reset
  10002  password expired       -> reset
  10003  active                 -> reset
  10004  locked by admin        -> reset is rejected
  10009  SAP unavailable        -> communication failure on reset
  99999  does not exist         -> generic verification failure
  any other 5-digit ID          -> active demo account

Valid demo clients: 100, 200, 400. Any other client is treated as "not found".

The mock never stores the password.
"""

from __future__ import annotations

import re

from .base import (
    AccountStatus,
    SapClient,
    SapRejected,
    SapUnavailable,
    SapUser,
)

MOCK_CLIENTS = {"100", "200", "400"}

_KNOWN_USERS: dict[str, tuple[str, str, AccountStatus]] = {
    "10001": ("E10001", "demo.locked@example.com", AccountStatus.LOCKED),
    "10002": ("E10002", "demo.expired@example.com", AccountStatus.PASSWORD_EXPIRED),
    "10003": ("E10003", "demo.active@example.com", AccountStatus.ACTIVE),
    "10004": ("E10004", "demo.admin@example.com", AccountStatus.LOCKED),
    "10009": ("E10009", "demo.down@example.com", AccountStatus.LOCKED),
}

_DEMO_ID = re.compile(r"^\d{5}$")


class MockSapClient(SapClient):
    def lookup(self, client: str, user_id: str) -> SapUser | None:
        if client not in MOCK_CLIENTS:
            return None

        known = _KNOWN_USERS.get(user_id)
        if known is not None:
            employee_id, email, status = known
            return SapUser(client, user_id, employee_id, email, status)

        if _DEMO_ID.match(user_id) and user_id != "99999":
            return SapUser(
                client=client,
                user_id=user_id,
                employee_id=f"E{user_id}",
                email=f"demo.{user_id}@example.com",
                status=AccountStatus.ACTIVE,
            )
        return None

    def unlock_and_reset(self, user: SapUser, new_password: str) -> None:
        if user.user_id == "10004":
            raise SapRejected("This account is locked by an administrator.")
        if user.user_id == "10009":
            raise SapUnavailable("Simulated SAP connection failure.")
        # In a real client this is where the RFC/OData call happens.
        _ = len(new_password)  # touch the value; never persist or log it
