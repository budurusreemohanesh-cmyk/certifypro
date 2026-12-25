"""Sends email through the SMTP server set in the environment."""

import logging
import re
import smtplib
import ssl
from contextlib import contextmanager
from email.message import EmailMessage
from email.utils import formataddr
from typing import Iterator, Optional, Tuple

from app.config import settings

logger = logging.getLogger("certifypro.mailer")

ADDRESS = re.compile(r"[^@\s,;<>\"]+@[^@\s,;<>\"]+\.[^@\s,;<>\".]+")


def is_ready() -> bool:
    """Whether outgoing email has been set up."""
    return bool(settings.SMTP_HOST and settings.SMTP_FROM)


def is_address(value: str) -> bool:
    """Whether text looks like one email address."""
    return len(value) <= 254 and bool(ADDRESS.fullmatch(value))


@contextmanager
def connection() -> Iterator[smtplib.SMTP]:
    """An open, signed-in connection to the mail server."""
    secure = ssl.create_default_context()
    if settings.SMTP_SECURITY == "ssl":
        server: smtplib.SMTP = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=30, context=secure)
    else:
        server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=30)
    try:
        if settings.SMTP_SECURITY == "starttls":
            server.starttls(context=secure)
        if settings.SMTP_USER:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        yield server
    finally:
        try:
            server.quit()
        except smtplib.SMTPException:
            server.close()


def build(
    to: str,
    subject: str,
    text: str,
    sender_name: str = "CertifyPro",
    reply_to: Optional[str] = None,
    pdf: Optional[Tuple[str, bytes]] = None,
) -> EmailMessage:
    """A plain message, optionally with one PDF attached."""
    message = EmailMessage()
    # Line breaks would let someone add their own headers
    message["Subject"] = " ".join(subject.split())
    message["From"] = formataddr((" ".join(sender_name.split()), settings.SMTP_FROM))
    message["To"] = to
    if reply_to:
        message["Reply-To"] = reply_to
    message.set_content(text)
    if pdf:
        message.add_attachment(pdf[1], maintype="application", subtype="pdf", filename=pdf[0])
    return message


def send_quietly(to: str, subject: str, text: str) -> None:
    """Sends one account message in the background. Problems go to the log, not to the person."""
    try:
        with connection() as server:
            server.send_message(build(to, subject, text))
    except (OSError, smtplib.SMTPException) as error:
        logger.error("Could not send '%s': %s", subject, error)
