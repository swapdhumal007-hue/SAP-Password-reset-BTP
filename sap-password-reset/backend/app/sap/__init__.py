"""SAP client selection."""

from __future__ import annotations

from ..config import Settings
from .base import SapClient
from .mock import MockSapClient


def build_sap_client(settings: Settings) -> SapClient:
    mode = settings.sap_mode.lower()
    if mode == "mock":
        return MockSapClient()
    if mode in {"rfc", "odata"}:
        # TODO: implement RfcSapClient (Cloud Connector + JCo) or
        # ODataSapClient (S/4HANA user-management APIs). Both must implement
        # SapClient.lookup() and SapClient.unlock_and_reset().
        raise NotImplementedError(
            f"SAP mode '{mode}' is not implemented yet. Set SAP_MODE=mock."
        )
    raise ValueError(f"Unknown SAP_MODE: {settings.sap_mode}")
