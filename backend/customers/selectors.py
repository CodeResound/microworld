"""Read-only query logic for the customers app (no side effects, §6)."""

from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, Any

from django.db.models import Avg, Count, Q, QuerySet
from django.utils import timezone
from inventory.constants import ProductStatus
from inventory.selectors import (
    card_variants_prefetch,
    get_product_by_id,
    is_product_publicly_visible,
    publicly_visible_q,
)

from customers.constants import RECENTLY_VIEWED_LIMIT, ActivityEventType, ReviewStatus
from customers.models import (
    ActivityEvent,
    Address,
    Customer,
    CustomerSession,
    CustomerToken,
    EmailChallenge,
    Review,
    StockAlert,
    TrustedDevice,
    WishlistItem,
)

# Annotations only: another app's model is never used at runtime here (§4).
if TYPE_CHECKING:
    from inventory.models import Product, ProductVariant


def get_customer_by_email(email: str) -> Customer | None:
    return Customer.objects.filter(email=email.strip().lower()).first()


def count_challenges_opened_since(customer: Customer, since: datetime) -> int:
    """Code challenges opened for the customer since ``since`` (the hourly code budget)."""
    return EmailChallenge.objects.filter(customer=customer, created_at__gte=since).count()


def get_customer_by_id(customer_id: Any) -> Customer | None:
    return Customer.objects.filter(pk=customer_id).first()


def lock_customer_for_update(customer_id: Any) -> Customer | None:
    """The customer row, locked (``SELECT ... FOR UPDATE``) until the transaction ends.

    The one lock that serializes writes about one customer: account deletion,
    address writes, and (per ``INTEGRATION.md`` §2) orders' checkout take it, so
    a check made under it (open obligations, the address limit) still holds when
    the write commits. Must run inside ``transaction.atomic()``. A no-op lock on
    SQLite. None for an unknown id.
    """
    return Customer.objects.select_for_update().filter(pk=customer_id).first()


def get_squatted_accounts(*, created_before: datetime) -> QuerySet[Customer]:
    """Accounts whose email was never verified, never signed in to, not deleted,
    and created before ``created_before`` — the purge's candidates. Whether
    another module still needs the row is asked separately (registered guards)."""
    return Customer.objects.filter(
        email_verified_at__isnull=True,
        last_login_at__isnull=True,
        deleted_at__isnull=True,
        created_at__lt=created_before,
    )


def customer_email_in_use(email: str, *, exclude_pk: Any = None) -> bool:
    """True when another account's current email is ``email`` (pending addresses do not count)."""
    queryset = Customer.objects.filter(email=email.strip().lower())
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    return queryset.exists()


def get_trusted_device_by_secret_hash(customer: Customer, device_id: str, secret_hash: str) -> TrustedDevice | None:
    """The unexpired trusted device matching both the id and its secret's hash, or None.

    Both are required: the id is only a label the client chose. The caller
    hashes the secret (``core.security.hash_opaque_token``).
    """
    if not secret_hash or not device_id:
        return None
    return TrustedDevice.objects.filter(
        customer=customer,
        device_id=device_id,
        secret_hash=secret_hash,
        trusted_until__gt=timezone.now(),
    ).first()


def get_trusted_devices(customer: Customer) -> QuerySet[TrustedDevice]:
    return customer.trusted_devices.filter(trusted_until__gt=timezone.now()).order_by("-last_seen_at")


def get_trusted_device(customer: Customer, device_pk: Any) -> TrustedDevice | None:
    """Ownership-scoped: another customer's device is indistinguishable from absent."""
    return customer.trusted_devices.filter(pk=device_pk).first()


def get_session_by_id(session_id: str) -> CustomerSession | None:
    """Session by primary key (the JWT ``csid``), or None — the per-request check."""
    if not session_id:
        return None
    return CustomerSession.objects.select_related("customer").filter(pk=session_id).first()


def get_session_by_refresh_hash(refresh_hash: str) -> CustomerSession | None:
    """Any session (active or not) for a refresh hash — used for reuse detection."""
    return CustomerSession.objects.select_related("customer").filter(refresh_token_hash=refresh_hash).first()


def get_active_session_by_refresh_hash_for_update(refresh_hash: str) -> CustomerSession | None:
    """Active session for a refresh hash, row-locked for rotation.

    Same race as the staff surface (authenticate.selectors): concurrent
    refreshes with one token must serialize or the second insert violates the
    per-device active-session constraint. Locks the session row alone
    (``of=("self",)``) because ``select_related`` joins the customer row and
    PostgreSQL refuses ``FOR UPDATE`` across a nullable join side. Must run
    inside ``transaction.atomic()``.
    """
    return (
        CustomerSession.objects.select_related("customer")
        .select_for_update(of=("self",))
        .filter(refresh_token_hash=refresh_hash, is_active=True)
        .first()
    )


def get_active_session_for_device(customer: Customer, device_id: str) -> CustomerSession | None:
    """The customer's active session on one device (at most one: a partial unique constraint)."""
    return CustomerSession.objects.filter(customer=customer, device_id=device_id, is_active=True).first()


def get_live_session_rows(customer: Customer) -> QuerySet[CustomerSession]:
    """Every row still marked active, least recently used first — expired ones
    included, which the device list hides but revocation must still reach."""
    return CustomerSession.objects.filter(customer=customer, is_active=True).order_by("last_used_at")


def get_live_session_row(customer: Customer, session_id: Any) -> CustomerSession | None:
    """One of the customer's own rows still marked active; another customer's is absent."""
    return CustomerSession.objects.filter(customer=customer, pk=session_id, is_active=True).first()


def get_active_family_sessions(family_id: Any) -> QuerySet[CustomerSession]:
    """Every active session of one refresh family (idx_csession_family)."""
    return CustomerSession.objects.filter(family_id=family_id, is_active=True)


def get_active_sessions(customer: Customer) -> QuerySet[CustomerSession]:
    """The customer's signed-in sessions: active and within both lifetimes,
    most recently used first (the account screen's device list)."""
    now = timezone.now()
    return CustomerSession.objects.filter(
        customer=customer, is_active=True, expires_at__gt=now, idle_expires_at__gt=now
    ).order_by("-last_used_at")


def get_addresses(customer: Customer) -> QuerySet[Address]:
    return customer.addresses.all()


def count_addresses(customer: Customer) -> int:
    return customer.addresses.count()


def get_address(customer: Customer, address_id: Any) -> Address | None:
    """Ownership-scoped: another customer's address is indistinguishable from absent."""
    return customer.addresses.filter(pk=address_id).first()


# Inventory's card prefetch: active variants with their coordinates (the swatches).
_CARD_VARIANTS = card_variants_prefetch("product__")


def get_wishlist(
    customer: Customer, *, include_hidden: bool = False, product_id: Any = None
) -> QuerySet[WishlistItem]:
    """Wishlist rows with the product card data prefetched (no N+1; active variants
    only, matching inventory's public card semantics). A product the storefront
    no longer shows is hidden from the customer, not deleted: it reappears if it
    is republished. Staff pass ``include_hidden`` to see every row."""
    rows = customer.wishlist_items.all()
    if not include_hidden:
        rows = rows.filter(publicly_visible_q("product__"))
    if product_id is not None:
        rows = rows.filter(product_id=product_id)
    return rows.select_related("product", "product__brand", "product__category").prefetch_related(
        "product__images", _CARD_VARIANTS
    )


def get_wishlist_item(customer: Customer, item_id: Any) -> WishlistItem | None:
    return customer.wishlist_items.filter(pk=item_id).first()


def is_on_wishlist(customer: Customer, product: Product, variant: ProductVariant | None) -> bool:
    return customer.wishlist_items.filter(product=product, variant=variant).exists()


def get_storefront_product(product_id: Any) -> Product | None:
    """The product when the storefront shows it (inventory's
    ``is_product_publicly_visible``: published, active brand, category and
    department); None when it is unknown or hidden, so a hidden id is
    indistinguishable from an absent one."""
    product = get_product_by_id(product_id)
    if product is None or not is_product_publicly_visible(product.pk):
        return None
    return product


def get_own_reviews(customer: Customer, *, product_id: Any = None) -> QuerySet[Review]:
    reviews = customer.reviews.select_related("product").order_by("-created_at")
    return reviews.filter(product_id=product_id) if product_id is not None else reviews


def get_own_review(customer: Customer, review_id: Any) -> Review | None:
    return customer.reviews.select_related("product").filter(pk=review_id).first()


def has_reviewed(customer: Customer, product: Product) -> bool:
    return customer.reviews.filter(product=product).exists()


def get_published_reviews_for_product(
    product_id: Any, *, ordering: str = "newest", rating: int | None = None
) -> QuerySet[Review]:
    """Storefront review list (published only; idx_review_product_status):
    ``newest`` first by default, or ``highest`` / ``lowest`` rating first
    (newest breaking ties), optionally only one star rating."""
    reviews = Review.objects.filter(
        product_id=product_id, status=ReviewStatus.PUBLISHED, product__status=ProductStatus.PUBLISHED
    ).select_related("customer")
    if rating is not None:
        reviews = reviews.filter(rating=rating)
    order = {"highest": ("-rating", "-created_at"), "lowest": ("rating", "-created_at")}.get(
        ordering, ("-created_at",)
    )
    return reviews.order_by(*order)


def get_rating_breakdown(product_id: Any) -> dict[str, int]:
    """How many published reviews give each star rating, ``{"5": n, … "1": n}``
    (every key present), for a published product; all zero otherwise."""
    counts = dict(
        Review.objects.filter(
            product_id=product_id, status=ReviewStatus.PUBLISHED, product__status=ProductStatus.PUBLISHED
        )
        .values_list("rating")
        .annotate(total=Count("id"))
        .values_list("rating", "total")
    )
    return {str(stars): counts.get(stars, 0) for stars in range(5, 0, -1)}


def get_rating_meta(product_id: Any) -> tuple[Decimal | None, int, dict[str, int]]:
    """(average to two places, count, breakdown) for the public review list's
    ``meta.rating``, from the one grouped query of ``get_rating_breakdown``.

    Published reviews of a published product only; ``(None, 0, all zero)``
    otherwise. The average is exact (sum of stars over count) rounded half up
    to two places, as ``get_rating_summary`` rounds the database average. The
    view rounds it for display with inventory's ``display_rating``, like the
    product card."""
    breakdown = get_rating_breakdown(product_id)
    count = sum(breakdown.values())
    if not count:
        return None, 0, breakdown
    stars = sum(int(rating) * n for rating, n in breakdown.items())
    average = (Decimal(stars) / Decimal(count)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return average, count, breakdown


def get_review_by_id(review_id: Any) -> Review | None:
    """Any customer's review by pk (staff moderation path), with its joins."""
    return Review.objects.select_related("customer", "product").filter(pk=review_id).first()


def lock_review_for_update(review_id: Any) -> Review | None:
    """The review row locked for moderation: its status and version (``updated_at``)
    read under the lock hold until the decision commits. Must run inside
    ``transaction.atomic()``."""
    return Review.objects.select_for_update().filter(pk=review_id).first()


def get_moderation_queue(
    status: str | None = ReviewStatus.PENDING, *, customer_id: Any | None = None
) -> QuerySet[Review]:
    """Moderation queue, oldest first (idx_review_status_time).

    ``status=None`` means every status, as the customer record's review list
    needs. ``customer_id`` narrows to one customer's reviews.
    """
    queryset = Review.objects.select_related("customer", "product")
    if status is not None:
        queryset = queryset.filter(status=status)
    if customer_id is not None:
        queryset = queryset.filter(customer_id=customer_id)
    return queryset.order_by("created_at")


def get_rating_summary(product_id: Any) -> tuple[Decimal | None, int]:
    """The (average to two places, count) of a product's published reviews,
    whatever the product's own status: the copy inventory stores on the product
    (``inventory.services.refresh_product_rating``), correct again the moment an
    archived product is republished."""
    aggregate = Review.objects.filter(product_id=product_id, status=ReviewStatus.PUBLISHED).aggregate(
        average=Avg("rating"), count=Count("id")
    )
    average = aggregate["average"]
    rounded = Decimal(str(average)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if average is not None else None
    return rounded, aggregate["count"]


def get_recently_viewed(customer: Customer) -> list[ActivityEvent]:
    """The customer's own recently-viewed products (deduplicated, newest first)."""
    events = (
        customer.activity_events.filter(publicly_visible_q("product__"), event_type=ActivityEventType.PRODUCT_VIEWED)
        .select_related("product", "product__brand", "product__category")
        .prefetch_related("product__images", _CARD_VARIANTS)
        .order_by("-created_at")[: RECENTLY_VIEWED_LIMIT * 3]
    )
    seen: set[Any] = set()
    unique: list[ActivityEvent] = []
    for event in events:
        if event.product_id in seen:
            continue
        seen.add(event.product_id)
        unique.append(event)
        if len(unique) >= RECENTLY_VIEWED_LIMIT:
            break
    return unique


def _newsletter_audience() -> QuerySet[Customer]:
    return Customer.objects.filter(
        is_active=True, deleted_at__isnull=True, email_verified_at__isnull=False, newsletter_opt_in=True
    )


def count_newsletter_recipients() -> int:
    """How many customers a product announcement would reach right now."""
    return _newsletter_audience().count()


def is_newsletter_recipient(customer_id: Any) -> bool:
    """Whether this customer would receive an announcement right now."""
    return _newsletter_audience().filter(pk=customer_id).exists()


def get_newsletter_recipients(*, after_pk: Any = None, limit: int = 200) -> list[Customer]:
    """The next page of announcement recipients, in primary-key order (a stable cursor).

    Active, not deleted, email verified, and opted in to the newsletter — the
    marketing audience (concepts/notifications.txt). Consumed by notifications.
    """
    queryset = _newsletter_audience()
    if after_pk is not None:
        queryset = queryset.filter(pk__gt=after_pk)
    return list(queryset.order_by("pk")[:limit])


def get_activity_for_customer(customer: Customer) -> QuerySet[ActivityEvent]:
    """Admin view of one customer's full activity timeline."""
    return customer.activity_events.select_related("product").order_by("-created_at")


def search_customers(query: str = "", *, status: str = "") -> QuerySet[Customer]:
    """Admin customer search: trigram-backed icontains over name, plus email/phone (§39.6).

    ``status``: ``"active"`` (signing in), ``"blocked"`` (blocked by staff —
    not deleted: a deleted account is inactive too, but nobody blocked it), or
    empty for every account.
    """
    queryset = Customer.objects.all()
    if status == "active":
        queryset = queryset.filter(is_active=True)
    elif status == "blocked":
        queryset = queryset.filter(is_active=False, deleted_at__isnull=True)
    if query:
        queryset = queryset.filter(Q(name__icontains=query) | Q(email__icontains=query) | Q(phone__icontains=query))
    return queryset


def get_own_stock_alerts(customer: Customer) -> QuerySet[StockAlert]:
    """The customer's alerts, newest first, with the variant and product for display."""
    return customer.stock_alerts.select_related("variant", "variant__product").order_by("-created_at")


def get_own_stock_alert(customer: Customer, alert_id: Any) -> StockAlert | None:
    return customer.stock_alerts.filter(pk=alert_id).first()


def lock_pending_stock_alert(alert_id: Any) -> StockAlert | None:
    """The alert, locked, while it is still pending; None once sent or removed.
    Must run inside ``transaction.atomic()``."""
    return StockAlert.objects.select_for_update().filter(pk=alert_id, notified_at__isnull=True).first()


def get_stock_alerts_ready() -> QuerySet[StockAlert]:
    """Pending alerts that can be sent now: the variant is active, in stock and
    on a product the storefront shows, and the account is active, not deleted
    and verified. Rides ``idx_stock_alert_pending``."""
    return (
        StockAlert.objects.filter(
            publicly_visible_q("variant__product__"),
            notified_at__isnull=True,
            variant__is_active=True,
            variant__stock_cached__gt=0,
            customer__is_active=True,
            customer__deleted_at__isnull=True,
            customer__email_verified_at__isnull=False,
        )
        .select_related("customer", "variant", "variant__product")
        .order_by("created_at")
    )


# --- emailed codes and links --------------------------------------------------


def get_challenge(challenge_id: Any) -> EmailChallenge | None:
    """A code challenge with its customer, any state (the resend and mail paths)."""
    return EmailChallenge.objects.select_related("customer").filter(pk=challenge_id).first()


def lock_challenge_for_update(challenge_id: Any, purpose: str) -> EmailChallenge | None:
    """A challenge of ``purpose`` with its customer, the challenge row locked
    (``of=("self",)``) so a code is checked and consumed once. Must run inside
    ``transaction.atomic()``."""
    return (
        EmailChallenge.objects.select_for_update(of=("self",))
        .select_related("customer")
        .filter(pk=challenge_id, purpose=purpose)
        .first()
    )


def lock_token_for_update(token_hash: str, purpose: str) -> CustomerToken | None:
    """An emailed link's row by its hash, locked (``of=("self",)``), with its
    customer. Must run inside ``transaction.atomic()``."""
    return (
        CustomerToken.objects.select_for_update(of=("self",))
        .select_related("customer")
        .filter(token_hash=token_hash, purpose=purpose)
        .first()
    )
