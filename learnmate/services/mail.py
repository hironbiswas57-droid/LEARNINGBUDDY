"""Sends account email through the configured SMTP server."""

from email.message import EmailMessage
import logging
import smtplib
import ssl

from ..config import settings

log = logging.getLogger(__name__)


def available() -> bool:
    return bool(settings.smtp_host and settings.smtp_from and settings.public_url)


def send(recipient: str, subject: str, text: str) -> bool:
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings.smtp_from, recipient, subject
    message.set_content(text)
    context = ssl.create_default_context()
    try:
        if settings.smtp_port == 465:
            server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15, context=context)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
        with server:
            if settings.smtp_port != 465:
                server.starttls(context=context)
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(message)
        return True
    except (OSError, smtplib.SMTPException) as exc:
        # The address and message stay out of the log.
        log.error("Account email could not be sent (%s).", type(exc).__name__)
        return False
