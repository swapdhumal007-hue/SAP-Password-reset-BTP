"""In-memory OTP challenge store.

This is intentionally simple for the starter. Before production, replace it
with Redis (or another shared, TTL-enabled store) so that multiple BTP app
instances see the same challenges and so restarts do not silently drop state.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field


@dataclass
class Challenge:
    id: str
    client: str
    user_id: str
    employee_id: str | None
    email: str | None
    otp_salt: str
    otp_hash: str
    expires_at: float
    created_at: float = field(default_factory=time.time)
    last_sent_at: float = field(default_factory=time.time)
    sends: int = 1
    attempts: int = 0
    verified: bool = False
    notification_sent: bool = False


class ChallengeStore:
    def __init__(self) -> None:
        self._items: dict[str, Challenge] = {}
        self._lock = threading.Lock()

    def create(self, challenge: Challenge) -> None:
        with self._lock:
            self._prune_locked()
            self._items[challenge.id] = challenge

    def get(self, challenge_id: str) -> Challenge | None:
        with self._lock:
            challenge = self._items.get(challenge_id)
            if challenge is None:
                return None
            if challenge.expires_at <= time.time():
                self._items.pop(challenge_id, None)
                return None
            return challenge

    def delete(self, challenge_id: str) -> None:
        with self._lock:
            self._items.pop(challenge_id, None)

    def reset(self) -> None:
        with self._lock:
            self._items.clear()

    def _prune_locked(self) -> None:
        now = time.time()
        expired = [key for key, item in self._items.items() if item.expires_at <= now]
        for key in expired:
            self._items.pop(key, None)


def new_challenge_id() -> str:
    return uuid.uuid4().hex
