"""Confirmation messages: email in the background, plus WhatsApp click-to-chat links."""
import logging
import smtplib
from datetime import datetime
from email.message import EmailMessage
from urllib.parse import quote

import httpx

from .config import settings
from .slots import local

log = logging.getLogger("uvicorn.error")


def nice_time(moment: datetime) -> str:
    m = local(moment)
    return f"{m:%a} {m.day} {m:%b}, {m.hour % 12 or 12}:{m:%M %p}"


def whatsapp_url(phone: str, text: str) -> str:
    return f"https://wa.me/91{phone}?text={quote(text)}"


def send_email(to: str, subject: str, body: str) -> None:
    """Runs after the response is sent. A mail failure must never undo a booking."""
    try:
        if settings.resend_api_key:
            httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {settings.resend_api_key}"},
                json={"from": settings.email_from, "to": [to], "subject": subject, "text": body},
                timeout=15,
            ).raise_for_status()
        elif settings.smtp_host:
            msg = EmailMessage()
            msg["From"], msg["To"], msg["Subject"] = settings.email_from, to, subject
            msg.set_content(body)
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
                smtp.starttls()
                if settings.smtp_user:
                    smtp.login(settings.smtp_user, settings.smtp_password)
                smtp.send_message(msg)
        else:
            log.info("EMAIL (not sent, no mail settings) to=%s | %s | %s", to, subject, body)
    except Exception:
        log.exception("Could not send email to %s", to)
