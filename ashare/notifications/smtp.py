"""SMTP transport for notification delivery; no business content is created here."""
from __future__ import annotations

import smtplib
import ssl
from collections.abc import Sequence
from email.message import Message


def send_mime_message(
    message: Message,
    *,
    host: str,
    port: int,
    username: str,
    password: str,
    recipients: Sequence[str],
    timeout: int = 25,
) -> None:
    """Send a pre-composed MIME message using the established SMTP modes."""
    context = ssl.create_default_context()
    if int(port) == 465:
        with smtplib.SMTP_SSL(host, int(port), context=context, timeout=timeout) as smtp:
            smtp.login(username, password)
            smtp.sendmail(username, list(recipients), message.as_string())
    else:
        with smtplib.SMTP(host, int(port), timeout=timeout) as smtp:
            smtp.ehlo()
            smtp.starttls(context=context)
            smtp.login(username, password)
            smtp.sendmail(username, list(recipients), message.as_string())
