"""Shared SMTP transport for business-owned MIME messages.

Message composition, recipients, attachments and business wording stay with
each report caller. This module only preserves the SMTP transport contract.
"""
from __future__ import annotations

import smtplib
import ssl
from email.message import Message
from collections.abc import Sequence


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
    """Send one already-composed MIME message using the legacy SMTP modes.

    Port 465 uses implicit TLS; all other ports use STARTTLS, matching the
    existing scanner implementations. No environment variables are read here.
    """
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
