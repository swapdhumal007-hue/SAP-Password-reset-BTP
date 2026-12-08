"""Structured audit logging.

Every event is a single JSON line. The logger hard-rejects any field whose name
contains "password" so a password can never end up in the audit trail by
accident.
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any

from .security import utcnow

audit_logger = logging.getLogger("sap_pwdreset.audit")

_FORBIDDEN_KEY_PARTS = ("password", "passwd", "pwd", "otp")


class AuditLogger:
    def __init__(self, path: str | None = None) -> None:
        self._lock = threading.Lock()
        self._path = Path(path) if path else None
        if self._path:
            self._path.parent.mkdir(parents=True, exist_ok=True)
        if not audit_logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(message)s"))
            audit_logger.addHandler(handler)
            audit_logger.setLevel(logging.INFO)
            audit_logger.propagate = False

    def record(self, event: str, **fields: Any) -> None:
        for key in fields:
            lowered = key.lower()
            if any(part in lowered for part in _FORBIDDEN_KEY_PARTS):
                raise ValueError(f"Refusing to audit sensitive field: {key}")

        payload = {
            "timestamp": utcnow().isoformat(),
            "event": event,
            **{key: value for key, value in fields.items() if value is not None},
        }
        line = json.dumps(payload, default=str, ensure_ascii=True)
        audit_logger.info(line)
        if self._path:
            with self._lock:
                with self._path.open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
