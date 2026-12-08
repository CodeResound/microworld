"""Domain exceptions for the orders app."""


class OrdersError(Exception):
    """Base class for orders domain errors."""

    def __init__(self, message: str, *, code: str, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}


class CartError(OrdersError):
    """Cart composition rules broken."""


class CartItemGoneError(CartError):
    """The cart line vanished (checkout in another tab emptied it); views answer 404."""

    def __init__(self) -> None:
        super().__init__("Cart item not found.", code="NOT_FOUND")


class CheckoutError(OrdersError):
    """Placement refused (empty cart, address, stock, price drift)."""


class TransitionError(OrdersError):
    """Status-machine rule broken (invalid edge or forbidden actor)."""
