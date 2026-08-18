"""Shared test fixtures for the customers app tests."""

from __future__ import annotations

from typing import Any

from rest_framework.test import APIClient

from customers.models import Customer
from customers.services import (
    build_customer_access_token,
    issue_customer_session,
    register_customer,
)

STRONG_PW = "Str0ng-Passphrase-17"


def make_customer(email: str = "sita@example.com", name: str = "Sita Sharma", **extra: Any) -> Customer:
    return register_customer(email=email, password=STRONG_PW, name=name, **extra)


def customer_token(customer: Customer, device_id: str = "web-test") -> str:
    session, _refresh = issue_customer_session(customer=customer, device_id=device_id)
    return build_customer_access_token(customer, session)


def customer_client(customer: Customer) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {customer_token(customer)}")
    return client
