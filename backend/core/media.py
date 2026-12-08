"""Media shared by every app that stores images (§2): upload validation, the
metadata-stripping sanitizer, their limits, and versioned stream URLs.

Versioned URLs.

Media is streamed through registered endpoints with
``Cache-Control: public, max-age=86400``. The path of a record's image never
changes, so a replaced logo kept its URL and browsers showed the old one for up
to a day. Every URL now carries ``?v=<version>``, derived from the owning
record's ``updated_at`` in microseconds. A new image means a new URL, and the
long cache stays safe. The streaming views ignore the query string.

``updated_at`` rather than the stored file name: a purged file's name can be
reused by a later upload, which would bring back a URL a browser still has
cached. The cost is one extra fetch after a text-only edit of the same record.
"""

from __future__ import annotations

import io
import uuid
import warnings
from datetime import datetime
from typing import Any

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps

# Upload limits (§14; enforced by validate_image_upload).
IMAGE_MAX_BYTES = 5 * 1024 * 1024
LOGO_MAX_BYTES = 2 * 1024 * 1024
IMAGE_ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")
# Stored extension per detected format: a file is named for what it is, never
# for what the client called it (sanitized_image_upload).
IMAGE_FORMAT_EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
# Quality of the metadata-stripping re-encode of an uploaded JPEG/WEBP original.
IMAGE_REENCODE_QUALITY = 90
# Decompression-bomb guard: width x height read from the header, before any
# full decode. Far above any real product photo (a 24 MP camera frame is
# 6000 x 4000) and well under Pillow's own 89 MP warning threshold.
IMAGE_MAX_PIXELS = 40_000_000


def versioned_media_url(path: str, changed_at: datetime) -> str:
    """``path`` with a cache-busting ``?v=`` that changes whenever ``changed_at`` does."""
    return f"{path}?v={int(changed_at.timestamp() * 1_000_000)}"


def validate_image_upload(uploaded_file: Any, *, max_bytes: int) -> str:
    """Content-validate an uploaded image; return its real format.

    Validates by decoding with Pillow — never by filename extension (the legacy
    system's extension-only check accepted ``.pdf`` on ImageFields;
    LEGACY_ANALYSIS.md §1.7). Raises ``ValidationError`` on oversize files,
    images over ``IMAGE_MAX_PIXELS``, undecodable bytes, or formats outside
    ``IMAGE_ALLOWED_FORMATS``.

    The pixel count is read from the header (``Image.open`` parses only that)
    before anything decodes the pixels, so a small, highly compressed file that
    expands to gigabytes (a decompression bomb) is refused up front. Pillow's
    own ``DecompressionBombWarning``/``DecompressionBombError`` count as
    invalid too.
    """
    if uploaded_file.size > max_bytes:
        raise ValidationError(
            f"Image exceeds the {max_bytes // (1024 * 1024)} MB limit.",
            code="image_too_large",
        )
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(uploaded_file) as probe:
                width, height = probe.size
                if width * height > IMAGE_MAX_PIXELS:
                    raise ValidationError(
                        f"Image exceeds the {IMAGE_MAX_PIXELS // 1_000_000} megapixel limit.",
                        code="image_too_large",
                    )
                probe.verify()
                image_format = probe.format or ""
    except ValidationError:
        raise
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise ValidationError(
            f"Image exceeds the {IMAGE_MAX_PIXELS // 1_000_000} megapixel limit.",
            code="image_too_large",
        ) from exc
    except Exception as exc:  # Pillow raises many types for corrupt input
        raise ValidationError("File is not a decodable image.", code="image_undecodable") from exc
    finally:
        uploaded_file.seek(0)
    if image_format not in IMAGE_ALLOWED_FORMATS:
        raise ValidationError(
            f"Image format must be one of: {', '.join(IMAGE_ALLOWED_FORMATS)}.",
            code="image_format_unsupported",
        )
    return image_format


def sanitized_image_upload(uploaded_file: Any, image_format: str) -> ContentFile:
    """The upload re-encoded without its metadata, under a server-generated name.

    Call only after ``validate_image_upload`` accepted the file (it bounds the
    decode with the pixel cap) and with the format it returned. The pixels are
    re-encoded in that same format: EXIF (GPS position, camera serial, time
    taken), XMP, comments and PNG text chunks are dropped; only the ICC colour
    profile is kept, because colours depend on it. The EXIF orientation is
    applied to the pixels first, so a portrait photo stays upright once its
    orientation tag is gone. JPEG and WEBP are written at quality 90, PNG
    losslessly; an animated image keeps its first frame.

    The returned file is named ``<uuid4 hex>.<extension of the detected
    format>``: the client's filename and extension never reach storage.
    """
    uploaded_file.seek(0)
    with Image.open(uploaded_file) as opened:
        opened.load()
        icc_profile = opened.info.get("icc_profile")
        pixels = ImageOps.exif_transpose(opened)
    # Pillow re-emits some metadata from ``info`` on save (a JPEG comment, for
    # one); the copy starts with none.
    pixels.info = {}
    if image_format == "JPEG" and pixels.mode not in ("RGB", "L", "CMYK"):
        pixels = pixels.convert("RGB")
    options: dict[str, Any] = {"optimize": True} if image_format in ("JPEG", "PNG") else {}
    if image_format in ("JPEG", "WEBP"):
        options["quality"] = IMAGE_REENCODE_QUALITY
    if icc_profile:
        options["icc_profile"] = icc_profile
    buffer = io.BytesIO()
    pixels.save(buffer, format=image_format, **options)
    uploaded_file.seek(0)
    return ContentFile(buffer.getvalue(), name=f"{uuid.uuid4().hex}.{IMAGE_FORMAT_EXTENSIONS[image_format]}")


# ---------------------------------------------------------------------------
# Query-parameter parsers (raise Django ``ValidationError``; views map the
# message onto ``error.details`` under the standard VALIDATION_ERROR envelope)
# ---------------------------------------------------------------------------
