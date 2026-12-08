"""Shared test fixtures for the customers app tests."""

from __future__ import annotations

from typing import Any

from django.contrib.auth.hashers import make_password
from django.utils import timezone
from rest_framework.test import APIClient

from customers.models import Customer
from customers.services import (
    build_customer_access_token,
    create_customer_account,
    issue_customer_session,
)

STRONG_PW = "Str0ng-Passphrase-17"


def make_customer(
    email: str = "sita@example.com", name: str = "Sita Sharma", *, verified: bool = True, **extra: Any
) -> Customer:
    """A customer created directly (no mail queued), verified unless asked otherwise."""
    customer = create_customer_account(email=email, password_hash=make_password(STRONG_PW), name=name, **extra)
    if verified:
        customer.email_verified_at = timezone.now()
        customer.save(update_fields=["email_verified_at"])
    return customer


def customer_token(customer: Customer, device_id: str = "web-test") -> str:
    session, _refresh = issue_customer_session(customer=customer, device_id=device_id)
    return build_customer_access_token(customer, session)


def customer_client(customer: Customer) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {customer_token(customer)}")
    return client


def trust_device(customer: Customer, device_id: str = "web") -> str:
    """Trust a device for the customer; returns the secret its cookie would carry."""
    from customers.services import _trust_device

    return _trust_device(customer, device_id, "")
