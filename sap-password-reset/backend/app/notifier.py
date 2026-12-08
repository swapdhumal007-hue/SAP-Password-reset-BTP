"""OTP and initial-password delivery.

Supported modes:
  console   development only, prints to stdout
  smtp      plain SMTP with optional STARTTLS (credentials from env)
  disabled  no delivery (useful for tests)
"""

from __future__ import annotations

import smtplib
import ssl
import sys
from email.message import EmailMessage
from typing import Protocol

from .config import Settings
from .security import mask_email


class Notifier(Protocol):
    name: str

    def send_otp(self, *, email: str, client: str, user_id: str, otp: str) -> bool: ...

    def send_initial_password(
        self,
        *,
        email: str,
        client: str,
        user_id: str,
        password: str,
    ) -> bool: ...


class ConsoleNotifier:
    name = "console"

    def send_otp(self, *, email: str, client: str, user_id: str, otp: str) -> bool:
        # Development only: the code goes to the developer's terminal.
        print(
            f"[otp] client={client} to={mask_email(email)} user={user_id} code={otp}",
            file=sys.stdout,
            flush=True,
        )
        return True

    def send_initial_password(
        self,
        *,
        email: str,
        client: str,
        user_id: str,
        password: str,
    ) -> bool:
        print(
            f"[initial-password] client={client} to={mask_email(email)} "
            f"user={user_id} password={password}",
            file=sys.stdout,
            flush=True,
        )
        return True


class DisabledNotifier:
    name = "disabled"

    def send_otp(self, *, email: str, client: str, user_id: str, otp: str) -> bool:
        return False

    def send_initial_password(
        self,
        *,
        email: str,
        client: str,
        user_id: str,
        password: str,
    ) -> bool:
        return False


class SmtpNotifier:
    name = "smtp"

    def __init__(self, settings: Settings) -> None:
        if not settings.smtp_host:
            raise ValueError("SMTP_HOST must be set when NOTIFICATION_MODE=smtp.")
        self._settings = settings

    def send_otp(self, *, email: str, client: str, user_id: str, otp: str) -> bool:
        body = (
            f"Hello,\n\n"
            f"Your verification code for SAP client {client}, user {user_id} "
            f"is:\n\n    {otp}\n\n"
            f"The code expires in 5 minutes. If you did not request it, ignore "
            f"this email and contact the IT Helpdesk.\n"
        )
        return self._send(email, "Your SAP verification code", body)

    def send_initial_password(
        self,
        *,
        email: str,
        client: str,
        user_id: str,
        password: str,
    ) -> bool:
        body = (
            f"Hello,\n\n"
            f"Your SAP account has been unlocked and your password has been "
            f"reset.\n\n"
            f"    Client:           {client}\n"
            f"    User ID:          {user_id}\n"
            f"    Initial password: {password}\n\n"
            f"Sign in to SAP and change this password immediately. Never share "
            f"it with anyone. If you did not request this reset, contact the IT "
            f"Helpdesk right away.\n"
        )
        return self._send(email, "Your SAP initial password", body)

    def _send(self, to: str, subject: str, body: str) -> bool:
        settings = self._settings
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = settings.smtp_from
        message["To"] = to
        message.set_content(body)

        with smtplib.SMTP(
            settings.smtp_host,
            settings.smtp_port,
            timeout=settings.smtp_timeout_seconds,
        ) as smtp:
            smtp.ehlo()
            if settings.smtp_starttls:
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
            if settings.smtp_username and settings.smtp_password:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)
        return True


class RedirectingNotifier:
    """Development helper: deliver everything to one real mailbox."""

    name = "redirect"

    def __init__(self, inner: Notifier, address: str) -> None:
        self._inner = inner
        self._address = address

    def send_otp(self, *, email: str, client: str, user_id: str, otp: str) -> bool:
        return self._inner.send_otp(
            email=self._address, client=client, user_id=user_id, otp=otp
        )

    def send_initial_password(
        self,
        *,
        email: str,
        client: str,
        user_id: str,
        password: str,
    ) -> bool:
        return self._inner.send_initial_password(
            email=self._address,
            client=client,
            user_id=user_id,
            password=password,
        )


def build_notifier(settings: Settings) -> Notifier:
    mode = settings.notification_mode.lower()
    if mode == "console":
        if settings.environment == "production":
            raise ValueError(
                "NOTIFICATION_MODE=console is not allowed in production. "
                "Configure SMTP or another email notifier."
            )
        notifier: Notifier = ConsoleNotifier()
    elif mode == "disabled":
        notifier = DisabledNotifier()
    elif mode == "smtp":
        notifier = SmtpNotifier(settings)
    else:
        raise ValueError(f"Unknown NOTIFICATION_MODE: {settings.notification_mode}")

    if settings.environment != "production" and settings.dev_email_override:
        return RedirectingNotifier(notifier, settings.dev_email_override)
    return notifier
