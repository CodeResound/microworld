"""Hook registry: how other apps plug security mail into the worker without an import cycle.

authenticate and customers call ``queue_security_email`` and
``record_recovery_request`` in this app. The worker then needs something only
they can do: create a one-time secret for one of their accounts, or decide
which account a recovery request names. Importing them from here would make
the dependency circular, so they register handlers from their own
``AppConfig.ready()`` and this app calls them by key. This app never imports
them.

- A *security renderer* receives the queued row and returns the message to send
  (recipient, subject, text, HTML). It creates the token or code at that moment
  and stores only its hash. It returns ``None`` when the message should not go
  out, for example an account that became inactive or whose address changed.
- A *recovery resolver* receives a ``RecoveryRequest`` and queues whatever
  security email the matching account should get, or nothing.

The newsletter audience works the same way. Product announcements go to the
customers the customers app says have opted in, and the one-click unsubscribe
turns that consent off in the customers app. It registers one
``NewsletterAudience`` provider; this app reads the audience and unsubscribes
only through it. Unlike the security hooks there is no "nothing registered"
default: marketing mail without an audience owner is a wiring fault, so
``get_newsletter_audience`` raises ``ImproperlyConfigured`` rather than send to
nobody or drop an unsubscribe.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from django.core.exceptions import ImproperlyConfigured

if TYPE_CHECKING:
    from notifications.models import OutboundEmail, RecoveryRequest


@dataclass(frozen=True)
class RenderedEmail:
    to_email: str
    subject: str
    body_text: str
    body_html: str


SecurityRenderer = Callable[["OutboundEmail"], RenderedEmail | None]
RecoveryResolver = Callable[["RecoveryRequest"], None]


class NewsletterRecipient(Protocol):
    """One announcement recipient: an account id and the address to write to."""

    @property
    def pk(self) -> Any: ...

    @property
    def email(self) -> str: ...


class NewsletterAudience(Protocol):
    """The owner of newsletter consent, as the announcement fan-out needs it.

    The audience is every account that would receive an announcement right now
    (for customers: active, not deleted, email verified, opted in).
    """

    def is_recipient(self, account_id: Any) -> bool:
        """Whether this account would receive an announcement right now."""
        ...

    def count(self) -> int:
        """How many accounts an announcement would reach right now."""
        ...

    def recipients(self, *, after_pk: Any, limit: int) -> Sequence[NewsletterRecipient]:
        """The next ``limit`` recipients after ``after_pk`` (``None``: from the start), in pk order."""
        ...

    def unsubscribe(self, *, account_id: Any, ip_address: str | None) -> bool:
        """Turn the newsletter off for this account; True when it changed."""
        ...


_security_renderers: dict[str, SecurityRenderer] = {}
_recovery_resolvers: dict[str, RecoveryResolver] = {}
_newsletter_audience: NewsletterAudience | None = None


def register_security_renderer(purpose: str, renderer: SecurityRenderer) -> None:
    _security_renderers[purpose] = renderer


def register_recovery_resolver(kind: str, resolver: RecoveryResolver) -> None:
    _recovery_resolvers[kind] = resolver


def get_security_renderer(purpose: str) -> SecurityRenderer | None:
    return _security_renderers.get(purpose)


def get_recovery_resolver(kind: str) -> RecoveryResolver | None:
    return _recovery_resolvers.get(kind)


def register_newsletter_audience(audience: NewsletterAudience) -> None:
    """Make ``audience`` the one newsletter audience (a later registration replaces it)."""
    global _newsletter_audience
    _newsletter_audience = audience


def get_newsletter_audience() -> NewsletterAudience:
    """The registered newsletter audience; ``ImproperlyConfigured`` when none is.

    Raised rather than answering "nobody", so an announcement is never recorded
    as sent to an empty audience and an unsubscribe is never silently dropped.
    """
    if _newsletter_audience is None:
        raise ImproperlyConfigured(
            "No newsletter audience is registered. The customers app registers it in "
            "CustomersConfig.ready(); check that it is in INSTALLED_APPS."
        )
    return _newsletter_audience
