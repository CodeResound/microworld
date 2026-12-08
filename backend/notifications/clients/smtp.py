"""SMTP transport for the notifications worker (§16 integration boundary).

- **Request:** one message (recipient, subject, text and HTML bodies, extra
  headers) sent through Django's configured email backend.
- **Response:** nothing on success. ``DeliveryError`` otherwise, marked
  retryable or permanent.
- **Timeout:** the ``timeout`` option of ``MAILERS['default']`` (env ``EMAIL_TIMEOUT``, default 10 s).
- **Retry:** decided by the worker from ``DeliveryError.retryable``:
  - a relay that is down, disconnects or answers 4xx is retryable;
  - a 5xx refusal of the sender, recipient or data is permanent.
- **Fallback:** none. A message the relay will not take ends ``failed`` in the
  delivery log for staff to see.
- **Security:**
  - credentials come only from settings;
  - headers are set from fixed values, and Django rejects CR/LF in any header,
    so the subject or recipient cannot inject headers;
  - no body is ever logged.
- **SDK:** the standard library ``smtplib`` through ``django.core.mail``; no
  third-party package.
"""

from __future__ import annotations

import smtplib

from django.conf import settings
from django.core.mail import EmailMultiAlternatives

from notifications.exceptions import DeliveryError
from notifications.handlers import RenderedEmail


def send(message: RenderedEmail, *, headers: dict[str, str] | None = None) -> None:
    reply_to = [settings.EMAIL_REPLY_TO] if settings.EMAIL_REPLY_TO else None
    email = EmailMultiAlternatives(
        subject=message.subject,
        body=message.body_text,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[message.to_email],
        reply_to=reply_to,
        headers=headers or {},
    )
    if message.body_html:
        email.attach_alternative(message.body_html, "text/html")
    try:
        email.send()
    except smtplib.SMTPRecipientsRefused as exc:
        raise DeliveryError("SMTPRecipientsRefused", retryable=False) from exc
    except (smtplib.SMTPSenderRefused, smtplib.SMTPDataError) as exc:
        code = getattr(exc, "smtp_code", 0) or 0
        raise DeliveryError(f"{type(exc).__name__} {code}", retryable=code < 500) from exc
    except (TimeoutError, smtplib.SMTPException, OSError) as exc:
        raise DeliveryError(type(exc).__name__, retryable=True) from exc
