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
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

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

_security_renderers: dict[str, SecurityRenderer] = {}
_recovery_resolvers: dict[str, RecoveryResolver] = {}


def register_security_renderer(purpose: str, renderer: SecurityRenderer) -> None:
    _security_renderers[purpose] = renderer


def register_recovery_resolver(kind: str, resolver: RecoveryResolver) -> None:
    _recovery_resolvers[kind] = resolver


def get_security_renderer(purpose: str) -> SecurityRenderer | None:
    return _security_renderers.get(purpose)


def get_recovery_resolver(kind: str) -> RecoveryResolver | None:
    return _recovery_resolvers.get(kind)
