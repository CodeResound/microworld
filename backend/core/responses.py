from typing import Any

from django.utils.cache import patch_cache_control
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response


def success_response(
    data: Any = None,
    message: str = "",
    meta: dict | None = None,
    http_status: int = status.HTTP_200_OK,
) -> Response:
    return Response(
        {
            "success": True,
            "message": message,
            "data": data if data is not None else {},
            "meta": meta if meta is not None else {},
        },
        status=http_status,
    )


def error_response(
    code: str,
    message: str,
    details: dict | list | None = None,
    meta: dict | None = None,
    http_status: int = status.HTTP_400_BAD_REQUEST,
) -> Response:
    return Response(
        {
            "success": False,
            "error": {
                "code": code,
                "message": message,
                "details": details if details is not None else {},
            },
            "meta": meta if meta is not None else {},
        },
        status=http_status,
    )


# Public storefront JSON may be cached this long by browsers and shared caches.
# Short on purpose: prices, availability and "open now" must not lag for long.
PUBLIC_JSON_MAX_AGE = 60


class PublicCacheMixin:
    """For an ``AllowAny`` view whose response is the same for every caller.

    Adds ``Cache-Control: public, max-age=60`` to successful GET/HEAD
    responses only, so an error, a 429 or anything personalised is never
    stored by a shared cache. A view that sets its own ``Cache-Control`` keeps it.
    """

    public_cache_max_age: int = PUBLIC_JSON_MAX_AGE

    def finalize_response(self, request: Request, response: Response, *args: Any, **kwargs: Any) -> Response:
        response = super().finalize_response(request, response, *args, **kwargs)  # type: ignore[misc]
        if (
            request.method in ("GET", "HEAD")
            and 200 <= response.status_code < 300
            and not response.has_header("Cache-Control")
        ):
            patch_cache_control(response, public=True, max_age=self.public_cache_max_age)
        return response
