"""End-to-end API tests using the mock SAP client and a capturing notifier."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

DEFAULT_PASSWORD = "Welcome@12345678"


class CapturingNotifier:
    name = "capture"

    def __init__(self) -> None:
        self.otp_calls: list[dict[str, str]] = []
        self.password_calls: list[dict[str, str]] = []
        self.fail_password_email = False

    def send_otp(self, *, email: str, client: str, user_id: str, otp: str) -> bool:
        self.otp_calls.append(
            {"email": email, "client": client, "user_id": user_id, "otp": otp}
        )
        return True

    def send_initial_password(
        self, *, email: str, client: str, user_id: str, password: str
    ) -> bool:
        if self.fail_password_email:
            return False
        self.password_calls.append(
            {
                "email": email,
                "client": client,
                "user_id": user_id,
                "password": password,
            }
        )
        return True


@pytest.fixture()
def ctx():
    settings = Settings(
        environment="test",
        expose_dev_otp=True,
        notification_mode="disabled",
        sap_mode="mock",
        identify_ip_limit=1000,
        identify_user_limit=1000,
        verify_ip_limit=1000,
        otp_resend_cooldown_seconds=0,
        audit_log_path=None,
    )
    app = create_app(settings)
    notifier = CapturingNotifier()
    app.state.notifier = notifier
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, notifier=notifier, settings=settings)


def start_challenge(
    ctx: SimpleNamespace,
    user_id: str,
    *,
    client: str = "100",
    employee_id: str | None = None,
):
    response = ctx.client.post(
        "/api/v1/challenges",
        json={"client": client, "user_id": user_id, "employee_id": employee_id},
    )
    assert response.status_code == 202, response.text
    return response.json()


def verify(ctx: SimpleNamespace, challenge_id: str, otp: str):
    return ctx.client.post(
        f"/api/v1/challenges/{challenge_id}/verify", json={"otp": otp}
    )


def test_happy_path_resets_to_initial_password_and_emails_it(ctx):
    challenge = start_challenge(ctx, "10001")
    assert challenge["dev_otp"] and len(challenge["dev_otp"]) == 6

    response = verify(ctx, challenge["challenge_id"], challenge["dev_otp"])
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["account_status"] == "locked"
    assert body["unlocked"] is True
    assert body["email_sent"] is True
    assert body["masked_email"] == "d***@example.com"
    assert body["reference"]

    assert len(ctx.notifier.password_calls) == 1
    sent = ctx.notifier.password_calls[0]
    assert sent["password"] == DEFAULT_PASSWORD
    assert sent["client"] == "100"
    assert sent["user_id"] == "10001"
    assert sent["email"] == "demo.locked@example.com"

    # The OTP is single-use.
    replay = verify(ctx, challenge["challenge_id"], challenge["dev_otp"])
    assert replay.status_code == 400
    assert replay.json()["detail"]["code"] == "invalid_code"


def test_configured_initial_password_is_used():
    settings = Settings(
        environment="test",
        expose_dev_otp=True,
        notification_mode="disabled",
        initial_password="Drychem@Init2026",
        identify_ip_limit=1000,
        identify_user_limit=1000,
        verify_ip_limit=1000,
        audit_log_path=None,
    )
    app = create_app(settings)
    notifier = CapturingNotifier()
    app.state.notifier = notifier

    with TestClient(app) as client:
        challenge = client.post(
            "/api/v1/challenges", json={"client": "100", "user_id": "10003"}
        ).json()
        response = client.post(
            f"/api/v1/challenges/{challenge['challenge_id']}/verify",
            json={"otp": challenge["dev_otp"]},
        )

    assert response.status_code == 200
    assert notifier.password_calls[0]["password"] == "Drychem@Init2026"


def test_unknown_user_gets_generic_response(ctx):
    challenge = start_challenge(ctx, "99999")
    assert challenge["dev_otp"] is None

    response = verify(ctx, challenge["challenge_id"], "123456")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "invalid_code"
    assert ctx.notifier.password_calls == []


def test_unknown_client_gets_generic_response(ctx):
    challenge = start_challenge(ctx, "10001", client="901")
    assert challenge["dev_otp"] is None


def test_employee_id_must_match(ctx):
    challenge = start_challenge(ctx, "10001", employee_id="E99999")
    assert challenge["dev_otp"] is None


def test_too_many_wrong_attempts(ctx):
    challenge = start_challenge(ctx, "10003")
    for _ in range(5):
        response = verify(ctx, challenge["challenge_id"], "000000")
        assert response.status_code == 400

    blocked = verify(ctx, challenge["challenge_id"], "000000")
    assert blocked.status_code == 400
    assert blocked.json()["detail"]["code"] == "too_many_attempts"

    again = verify(ctx, challenge["challenge_id"], "000000")
    assert again.json()["detail"]["code"] == "invalid_code"


def test_admin_locked_user_is_rejected(ctx):
    challenge = start_challenge(ctx, "10004")
    response = verify(ctx, challenge["challenge_id"], challenge["dev_otp"])
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "sap_rejected"
    assert ctx.notifier.password_calls == []


def test_sap_unavailable_is_reported(ctx):
    challenge = start_challenge(ctx, "10009")
    response = verify(ctx, challenge["challenge_id"], challenge["dev_otp"])
    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "sap_error"


def test_email_failure_still_resets_but_warns(ctx):
    ctx.notifier.fail_password_email = True
    challenge = start_challenge(ctx, "10003")
    response = verify(ctx, challenge["challenge_id"], challenge["dev_otp"])
    assert response.status_code == 200
    body = response.json()
    assert body["email_sent"] is False
    assert "Helpdesk" in body["message"]


def test_resend_invalidates_previous_code(ctx):
    challenge = start_challenge(ctx, "10002")
    old_code = challenge["dev_otp"]

    resent = ctx.client.post(
        f"/api/v1/challenges/{challenge['challenge_id']}/resend"
    )
    assert resent.status_code == 200, resent.text
    new_code = resent.json()["dev_otp"]
    assert new_code != old_code

    wrong = verify(ctx, challenge["challenge_id"], old_code)
    assert wrong.status_code == 400

    right = verify(ctx, challenge["challenge_id"], new_code)
    assert right.status_code == 200


def test_client_field_is_required(ctx):
    response = ctx.client.post(
        "/api/v1/challenges", json={"user_id": "10001"}
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_request"


def test_weak_initial_password_is_rejected_at_startup():
    settings = Settings(
        environment="test",
        notification_mode="disabled",
        initial_password="weak",
    )
    with pytest.raises(ValueError, match="INITIAL_PASSWORD"):
        create_app(settings)


def test_policy_endpoint(ctx):
    response = ctx.client.get("/api/v1/policy")
    assert response.status_code == 200
    assert response.json()["min_length"] == 12


def test_production_defaults_allowed_clients_to_100():
    settings = Settings(
        environment="production",
        otp_hmac_secret="prod-test-secret-0123456789-abcdef-0123456789",
        notification_mode="disabled",
    )
    assert settings.allowed_clients == ["100"]


def test_disallowed_client_does_not_call_sap_or_send_otp(ctx, monkeypatch):
    ctx.settings.allowed_clients = ["100"]
    lookup_calls: list[tuple[str, str]] = []
    original_lookup = ctx.client.app.state.sap.lookup

    def spy_lookup(client: str, user_id: str):
        lookup_calls.append((client, user_id))
        return original_lookup(client, user_id)

    monkeypatch.setattr(ctx.client.app.state.sap, "lookup", spy_lookup)

    blocked = start_challenge(ctx, "10001", client="200")
    assert blocked["dev_otp"] is None
    assert lookup_calls == []
    assert ctx.notifier.otp_calls == []

    verify_blocked = verify(ctx, blocked["challenge_id"], "123456")
    assert verify_blocked.status_code == 400
    assert verify_blocked.json()["detail"]["code"] == "invalid_code"

    allowed = start_challenge(ctx, "10001", client="100")
    assert allowed["dev_otp"] is not None
    assert lookup_calls == [("100", "10001")]


def test_invalid_allowed_clients_rejected():
    with pytest.raises(ValueError, match="ALLOWED_CLIENTS"):
        Settings(environment="test", allowed_clients=[])

    with pytest.raises(ValueError, match="Invalid SAP client"):
        Settings(environment="test", allowed_clients=["10"])
