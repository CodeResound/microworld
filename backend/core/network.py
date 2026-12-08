"""What a request is keyed on: its client address, or an identity it submitted (§2).

``client_ip`` is shared by every app that records request IPs;
``submitted_text`` by the per-identity throttles of both sign-in surfaces
(``authenticate`` and ``customers``).

DRF's throttles and django-axes already resolve "the client's address" through
``NUM_PROXIES``; audit surfaces (auth events, session rows, file-download
records) previously read ``REMOTE_ADDR`` raw, so behind a TLS-terminating
proxy every row recorded the proxy instead of the client (2026-08-17 security
audit, S7). One resolver keeps all three surfaces telling the same story.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from django.http import HttpRequest
from rest_framework.settings import api_settings


def client_ip(request: HttpRequest) -> str | None:
    """The address DRF's throttles would attribute this request to.

    Mirrors ``rest_framework.throttling.BaseThrottle.get_ident``: with
    ``NUM_PROXIES=0`` (the default) ``X-Forwarded-For`` is client-forgeable
    noise and is ignored; with ``N > 0`` the address ``N`` hops from the right
    of ``X-Forwarded-For`` is the first one a trusted proxy wrote.
    """
    num_proxies = api_settings.NUM_PROXIES
    remote_addr = request.META.get("REMOTE_ADDR")
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if not num_proxies or not forwarded_for:
        return remote_addr
    addrs = forwarded_for.split(",")
    return addrs[-min(num_proxies, len(addrs))].strip()


def submitted_text(request: Any, field: str, *, accept_numbers: bool) -> str:
    """The raw text of ``field`` in the request body, or ``""`` when there is none.

    Throttles run before the serializer, so ``request.data`` is still whatever
    the client sent: a JSON array body is a ``list``, and a field can hold any
    JSON value. Reading either as a dict of strings raised, and the throttle
    answered an unauthenticated request with a 500 (2026-09-27). A non-object
    body, a missing field, or a value that is not text gives ``""`` — no key,
    so the serializer's 400 is the answer. Booleans are never text.

    ``accept_numbers``: a number is returned as its text (``5`` → ``"5"``),
    the way a ``CharField`` reads it, so ``5`` and ``"5"`` share a bucket. A
    field whose serializer refuses numbers passes ``False`` and gets ``""``.

    The caller normalizes the result the way its serializer does.
    """
    data = request.data
    if not isinstance(data, Mapping):
        return ""
    value = data.get(field, "")
    if isinstance(value, str):
        return value
    if accept_numbers and not isinstance(value, bool) and isinstance(value, int | float):
        return str(value)
    return ""
