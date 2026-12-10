"""Application configuration.

All settings can be supplied as environment variables (see .env.example).
Secrets must never be committed. In production, inject them through the BTP
Credential Store / a user-provided service, not through manifest.yml.
"""

from __future__ import annotations

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-change-me-not-for-production-use-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SAP Self-Service Account Unlock & Password Reset"
    environment: str = "development"  # development | test | production
    api_prefix: str = "/api/v1"

    # Comma-free JSON list, e.g. CORS_ORIGINS='["https://portal.example.com"]'
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # --- OTP -------------------------------------------------------------
    otp_hmac_secret: str = DEV_SECRET
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    otp_resend_cooldown_seconds: int = 60
    otp_max_sends_per_challenge: int = 4

    # --- Rate limits (per window) ---------------------------------------
    identify_ip_limit: int = 20
    identify_ip_window_seconds: int = 300
    identify_user_limit: int = 5
    identify_user_window_seconds: int = 900
    verify_ip_limit: int = 30
    verify_ip_window_seconds: int = 300

    # --- Initial password -------------------------------------------------
    # Applied automatically after successful OTP verification and emailed to
    # the user. Override per environment; never expose it in the browser.
    initial_password: str = Field(default="Welcome@12345678", repr=False)

    # --- Integrations ----------------------------------------------------
    sap_mode: str = "mock"  # mock | rfc | odata
    # Comma-free JSON list, e.g. ALLOWED_CLIENTS='["100"]'.
    # Defaults to ["100"] when environment == "production".
    allowed_clients: list[str] | None = None
    notification_mode: str = "console"  # console | smtp | disabled
    audit_log_path: str | None = None

    # --- SMTP (used when notification_mode=smtp) --------------------------
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = Field(default=None, repr=False)
    smtp_from: str = "no-reply@drychem.example"
    smtp_starttls: bool = True
    smtp_timeout_seconds: int = 15

    # Development only: send every notification to this address instead of the
    # address stored in mock SAP data. Ignored (and blocked) in production.
    dev_email_override: str | None = None

    # --- Password policy -------------------------------------------------
    password_min_length: int = 12
    password_max_length: int = 40
    password_require_upper: bool = True
    password_require_lower: bool = True
    password_require_digit: bool = True
    password_require_special: bool = True

    # --- Local development only -----------------------------------------
    # Returning the OTP in the API response is convenient for local testing
    # and is hard-blocked when environment == "production".
    expose_dev_otp: bool = False
    trust_proxy_headers: bool = False

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> "Settings":
        if self.allowed_clients is not None:
            cleaned = [c.strip() for c in self.allowed_clients]
            if not cleaned:
                raise ValueError("ALLOWED_CLIENTS must not be empty.")
            for c in cleaned:
                if len(c) != 3 or not c.isdigit():
                    raise ValueError(
                        f"Invalid SAP client in ALLOWED_CLIENTS: {c!r}. Expected 3 digits."
                    )
            self.allowed_clients = cleaned

        if self.environment == "production":
            if self.allowed_clients is None:
                self.allowed_clients = ["100"]
            if self.otp_hmac_secret == DEV_SECRET:
                raise ValueError("OTP_HMAC_SECRET must be set in production.")
            if self.expose_dev_otp:
                raise ValueError("EXPOSE_DEV_OTP must be false in production.")
            if "*" in self.cors_origins:
                raise ValueError("Wildcard CORS origins are not allowed in production.")
            if self.dev_email_override:
                raise ValueError("DEV_EMAIL_OVERRIDE is not allowed in production.")
        return self
