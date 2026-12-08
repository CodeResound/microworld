"""The global handler honours an app's own code on a mapped DRF exception.

An exception raised before any view runs (authenticate's credential gates are
raised by the authenticator) cannot be translated by a view, so it carries its
documented ``APP_RESOURCE_REASON`` code as ``error_code``; the handler must use
it instead of the generic code for the DRF class it subclasses.
"""

from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import NotAcceptable, ParseError, PermissionDenied, UnsupportedMediaType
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


# --- DRF exceptions that used to fall through to the undocumented "ERROR" code ---


def test_a_parse_error_has_a_named_code_and_a_fixed_message():
    parser_detail = "JSON parse error - Expecting value: line 1 column 1 (char 0)"
    response = _handle(ParseError(parser_detail))

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data["error"]["code"] == ErrorCode.MALFORMED_REQUEST
    assert response.data["error"]["message"] == "The request body could not be parsed."
    assert response.data["error"]["details"] == {}


def test_an_unsupported_media_type_has_a_named_code_and_a_fixed_message():
    response = _handle(UnsupportedMediaType("text/x-evil"))

    assert response.status_code == status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    assert response.data["error"]["code"] == ErrorCode.UNSUPPORTED_MEDIA_TYPE
    assert response.data["error"]["message"] == "Unsupported media type."
    assert "text/x-evil" not in str(response.data)


def test_not_acceptable_has_a_named_code_and_a_fixed_message():
    response = _handle(NotAcceptable())

    assert response.status_code == status.HTTP_406_NOT_ACCEPTABLE
    assert response.data["error"]["code"] == ErrorCode.NOT_ACCEPTABLE
    assert response.data["error"]["message"] == "The requested response format is not available."


# --- An unhandled exception is logged without its message text ---


def test_an_unhandled_exception_logs_its_type_and_frames_but_never_its_message(caplog):
    import logging

    from django.db import IntegrityError

    detail = "duplicate key value violates unique constraint DETAIL: Key (email)=(sita@example.com) already exists."
    try:
        raise IntegrityError(detail)
    except IntegrityError as exc:
        with caplog.at_level(logging.ERROR, logger="core.exceptions"):
            response = _handle(exc)

    assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
    (record,) = [r for r in caplog.records if r.name == "core.exceptions"]
    rendered = logging.Formatter().format(record) + repr(record.__dict__)
    assert "sita@example.com" not in rendered
    assert "IntegrityError" in record.getMessage()
    assert "test_an_unhandled_exception_logs_its_type" in rendered  # the frames are still there


# --- Django's upload guards, raised while DRF parses the body inside a view ---


def test_too_many_files_is_a_400_bad_request_not_a_500():
    """DATA_UPLOAD_MAX_NUMBER_FILES is 1; a second file raised TooManyFilesSent
    from request.data, which fell through to a 500 (DEBUG_HISTORY 2026-12-08)."""
    from django.http.multipartparser import TooManyFilesSent

    response = _handle(TooManyFilesSent("Too many files"))

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data["error"] == {"code": ErrorCode.BAD_REQUEST, "message": "Bad request.", "details": {}}
