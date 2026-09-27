"""The global handler honours an app's own code on a mapped DRF exception.

An exception raised before any view runs (authenticate's credential gates are
raised by the authenticator) cannot be translated by a view, so it carries its
documented ``APP_RESOURCE_REASON`` code as ``error_code``; the handler must use
it instead of the generic code for the DRF class it subclasses.
"""

from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APIRequestFactory

from core.constants import ErrorCode
from core.exceptions import global_exception_handler


def _handle(exc):
    request = APIRequestFactory().get("/api/v1/anything/")
    return global_exception_handler(exc, {"request": request, "view": None})


class _CodedDenial(PermissionDenied):
    error_code = "APP_RESOURCE_REASON"


def test_a_subclass_error_code_replaces_the_generic_code():
    response = _handle(_CodedDenial("Finish setup first."))

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.data["error"]["code"] == "APP_RESOURCE_REASON"
    assert response.data["error"]["message"] == "Finish setup first."


def test_a_plain_drf_exception_keeps_the_generic_code():
    response = _handle(PermissionDenied())

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.data["error"]["code"] == ErrorCode.PERMISSION_DENIED
