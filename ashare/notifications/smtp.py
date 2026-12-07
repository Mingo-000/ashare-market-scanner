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
    timeout: int = 120,
) -> None:
    """Send a pre-composed MIME message using the established SMTP modes."""
    context = ssl.create_default_context()
    payload = message.as_bytes()
    recipient_list = list(recipients)

    def submit(smtp):
        smtp.ehlo()
        advertised_size = smtp.esmtp_features.get("size")
        if advertised_size:
            try:
                maximum = int(advertised_size.split()[0])
            except (TypeError, ValueError):
                maximum = None
            if maximum is not None and len(payload) > maximum:
                raise ValueError(
                    f"SMTP server SIZE limit exceeded: message_bytes={len(payload)}, limit_bytes={maximum}"
                )
        try:
            smtp.sendmail(username, recipient_list, payload)
        except smtplib.SMTPServerDisconnected as exc:
            raise smtplib.SMTPServerDisconnected(
                f"SMTP disconnected during submission: message_bytes={len(payload)}, timeout={timeout}s; "
                "delivery status is unknown, so automatic retry was intentionally avoided"
            ) from exc

    if int(port) == 465:
        with smtplib.SMTP_SSL(host, int(port), context=context, timeout=timeout) as smtp:
            smtp.login(username, password)
            submit(smtp)
    else:
        with smtplib.SMTP(host, int(port), timeout=timeout) as smtp:
            smtp.ehlo()
            smtp.starttls(context=context)
            smtp.ehlo()
            smtp.login(username, password)
            submit(smtp)
