"""Shared MIME container assembly for business-owned report emails.

Callers retain ownership of wording, image selection/order and attachment
selection/order. This module only assembles the common multipart structure.
"""
from __future__ import annotations

from collections.abc import Sequence
from email.mime.application import MIMEApplication
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


InlineImage = tuple[str, str, bytes, str | None]
Attachment = tuple[str, bytes, str]


def build_related_message(
    *,
    subject: str,
    sender: str,
    recipients: Sequence[str],
    plain_text: str,
    html_text: str,
    inline_images: Sequence[InlineImage] = (),
    attachments: Sequence[Attachment] = (),
) -> MIMEMultipart:
    """Build the legacy mixed/related/alternative MIME tree.

    Inline image tuples are (content_id, filename, bytes, optional_subtype).
    Attachment tuples are (filename, bytes, subtype).
    """
    message = MIMEMultipart("mixed")
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = ", ".join(recipients)

    related = MIMEMultipart("related")
    alternative = MIMEMultipart("alternative")
    alternative.attach(MIMEText(plain_text, "plain", "utf-8"))
    alternative.attach(MIMEText(html_text, "html", "utf-8"))
    related.attach(alternative)

    for content_id, filename, payload, subtype in inline_images:
        if subtype is None:
            part = MIMEImage(payload)
        else:
            part = MIMEImage(payload, _subtype=subtype)
        part.add_header("Content-ID", f"<{content_id}>")
        part.add_header("Content-Disposition", "inline", filename=filename)
        related.attach(part)
    message.attach(related)

    for filename, payload, subtype in attachments:
        part = MIMEApplication(payload, _subtype=subtype)
        part.add_header("Content-Disposition", "attachment", filename=filename)
        message.attach(part)
    return message
