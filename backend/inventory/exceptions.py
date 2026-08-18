"""Domain exceptions for the inventory app.

Services raise these; views translate them onto the standard error envelope
(§7) with the matching ``constants.ErrorCode``.
"""


class InventoryError(Exception):
    """Base class for inventory domain errors."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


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
