"""Domain exceptions for the inventory app.

Services raise these; views translate them onto the standard error envelope
(§7) with the matching ``constants.ErrorCode``.
"""


class InventoryError(Exception):
    """Base class for inventory domain errors."""

    def __init__(self, message: str, *, code: str, details: dict[str, list[str]] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        # Per-field messages for ``error.details`` (a uniqueness race that lost
        # past the serializer surfaces like the validator it slipped past).
        self.details = details or {}


class TreeInvalidError(InventoryError):
    """Category tree rule broken (depth, cycle, department mismatch)."""


class RecordInUseError(InventoryError):
    """A PROTECT-referenced record cannot be deleted."""


class LifecycleError(InventoryError):
    """An illegal status transition or a blocked publish/delete."""


class CoordinatesError(InventoryError):
    """Variant attribute coordinates incomplete, mismatched, or duplicated."""


class StockError(InventoryError):
    """Ledger rule broken (zero quantity, oversell)."""


class OversizeImageError(Exception):
    """A stored image declares more pixels than ``IMAGE_MAX_PIXELS``; it is never decoded.

    Not an API error: raised by ``services.build_image_derivatives`` for files
    stored before the upload cap existed, and reported by its command as skipped.
    """
