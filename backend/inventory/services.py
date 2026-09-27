"""Business logic for the inventory app.

Services receive validated data only (never raw request dicts), own every
write, and wrap multi-table writes in ``atomic()`` (§6). Reads live in
``selectors.py``. Every consequential staff mutation emits one central audit
event (`audit.services.record_event`); order-driven stock writes carry the
order reference instead of a staff actor.
"""

from __future__ import annotations

import io
import logging
import os
import uuid
from collections.abc import Callable
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from audit.services import record_event
from core.nepal.calendar import nepal_today
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.db.models import F, ProtectedError
from django.utils import timezone
from PIL import Image, ImageOps

from inventory.constants import (
    CATEGORY_MAX_DEPTH,
    IMAGE_DERIVATIVE_QUALITY,
    IMAGE_DERIVATIVE_WIDTHS,
    AttributeValueType,
    ErrorCode,
    ProductStatus,
    StockMovementReason,
)
from inventory.exceptions import (
    CoordinatesError,
    InventoryError,
    LifecycleError,
    RecordInUseError,
    StockError,
    TreeInvalidError,
)
from inventory.models import (
    Attribute,
    AttributeValue,
    Category,
    Product,
    ProductAttributeValue,
    ProductImage,
    ProductSpecification,
    ProductVariant,
    ProductViewDaily,
    RelatedProduct,
    StockMovement,
    StockRiskSnapshot,
    VariantAttributeValue,
)
from inventory.selectors import count_stock_at_risk

logger = logging.getLogger(__name__)


def _audit(actor: Any, action: str, entity_type: str, entity_id: Any, summary: str, **extra: Any) -> None:
    """Emit one central audit event for a staff mutation (best-effort by audit's contract)."""
    record_event(
        app_label="inventory",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        actor_type="admin" if getattr(actor, "is_staff", False) else "system",
        actor_id=getattr(actor, "id", None),
        actor_label=getattr(actor, "username", "") or "system",
        summary=summary,
        **extra,
    )


# ---------------------------------------------------------------------------
# Taxonomy
# ---------------------------------------------------------------------------


_TAXONOMY_IN_USE = {
    "department": ErrorCode.DEPARTMENT_IN_USE,
    "brand": ErrorCode.BRAND_IN_USE,
    "product_type": ErrorCode.PRODUCT_TYPE_IN_USE,
    "attribute": ErrorCode.ATTRIBUTE_IN_USE,
    "attribute_value": ErrorCode.ATTRIBUTE_VALUE_IN_USE,
}


def create_taxonomy_record(*, actor: Any, model: type, entity_type: str, **data: Any):
    """Create a simple taxonomy record (Department / Brand / ProductType / Attribute)."""
    instance = model.objects.create(**data)
    _audit(actor, f"{entity_type}_created", entity_type, instance.id, f"Created {entity_type} '{instance}'.")
    return instance


# The generic taxonomy records that own an uploaded file, and its field.
# (Categories have their own update/delete services, which purge ``image``.)
_TAXONOMY_FILE_FIELD = {"brand": "logo"}


def update_taxonomy_record(*, actor: Any, instance: Any, entity_type: str, **data: Any):
    """Update a simple taxonomy record. Attribute value_type is locked once values exist."""
    if (
        entity_type == "attribute"
        and "value_type" in data
        and data["value_type"] != instance.value_type
        and instance.values.exists()
    ):
        raise LifecycleError("value_type cannot change once values exist.", code=ErrorCode.ATTRIBUTE_TYPE_LOCKED)
    file_field = _TAXONOMY_FILE_FIELD.get(entity_type)
    stored = getattr(instance, file_field) if file_field else None
    replaced = stored.name if file_field and file_field in data and stored else None
    for field, value in data.items():
        setattr(instance, field, value)
    instance.save()
    current = getattr(instance, file_field) if file_field else None
    if replaced and replaced != (current.name if current else None):
        # A removed or replaced logo is purged from storage,
        # after commit, so a rolled-back update never points at a deleted file.
        storage = stored.storage
        transaction.on_commit(lambda: storage.delete(replaced))
    _audit(actor, f"{entity_type}_updated", entity_type, instance.id, f"Updated {entity_type} '{instance}'.")
    return instance


def delete_taxonomy_record(*, actor: Any, instance: Any, entity_type: str) -> None:
    """Delete a taxonomy record; PROTECT references surface as a stable in-use error.

    A deleted brand's logo file is purged too, after commit and only once the
    row is actually gone. A refused (in-use) delete keeps both the row and the file.
    """
    label, instance_id = str(instance), instance.id
    file_field = _TAXONOMY_FILE_FIELD.get(entity_type)
    stored = getattr(instance, file_field) if file_field else None
    name = stored.name if stored else None
    storage = stored.storage if name else None
    _delete_guarded(instance, code=_TAXONOMY_IN_USE[entity_type], label=entity_type.replace("_", " ").capitalize())
    if name:
        transaction.on_commit(lambda: storage.delete(name))
    _audit(actor, f"{entity_type}_deleted", entity_type, instance_id, f"Deleted {entity_type} '{label}'.")


def _delete_guarded(instance: Any, *, code: str, label: str) -> None:
    try:
        instance.delete()
    except ProtectedError as exc:
        raise RecordInUseError(f"{label} is referenced and cannot be deleted.", code=code) from exc


def validate_category_tree(*, department: Any, parent: Category | None, instance: Category | None = None) -> None:
    """Enforce the tree rules (DATA_CONTRACT §2): same department, depth ≤ 3, no cycles."""
    if parent is None:
        return
    if parent.department_id != department.id:
        raise TreeInvalidError(
            "A category's department must match its parent's department.",
            code=ErrorCode.CATEGORY_TREE_INVALID,
        )
    depth, node = 2, parent
    while node.parent_id is not None:
        node = node.parent
        depth += 1
        if instance is not None and node.id == instance.id:
            raise TreeInvalidError("A category cannot be its own ancestor.", code=ErrorCode.CATEGORY_TREE_INVALID)
        if depth > CATEGORY_MAX_DEPTH:
            break
    if depth > CATEGORY_MAX_DEPTH:
        raise TreeInvalidError(
            f"Category tree depth is limited to {CATEGORY_MAX_DEPTH}.",
            code=ErrorCode.CATEGORY_TREE_INVALID,
        )
    if instance is not None and parent.id == instance.id:
        raise TreeInvalidError("A category cannot be its own parent.", code=ErrorCode.CATEGORY_TREE_INVALID)


@transaction.atomic
def create_category(*, actor: Any, **data: Any) -> Category:
    validate_category_tree(department=data["department"], parent=data.get("parent"))
    category = Category.objects.create(**data)
    _audit(actor, "category_created", "category", category.id, f"Created category '{category.name}'.")
    return category


@transaction.atomic
def update_category(*, actor: Any, category: Category, **data: Any) -> Category:
    if "product_type" in data and category.product_type_id is not None:
        new_type = data["product_type"]
        if (new_type is None or new_type.id != category.product_type_id) and category.products.exists():
            raise LifecycleError(
                "product_type cannot change while products exist in this category.",
                code=ErrorCode.CATEGORY_TYPE_LOCKED,
            )
    department = data.get("department", category.department)
    parent = data.get("parent", category.parent)
    validate_category_tree(department=department, parent=parent, instance=category)
    replaced = category.image.name if "image" in data and category.image else None
    storage = category.image.storage
    for field, value in data.items():
        setattr(category, field, value)
    category.save()
    if replaced and replaced != (category.image.name if category.image else None):
        # A removed or replaced image is purged after commit, like a brand logo.
        transaction.on_commit(lambda: storage.delete(replaced))
    _audit(actor, "category_updated", "category", category.id, f"Updated category '{category.name}'.")
    return category


def delete_category(*, actor: Any, category: Category) -> None:
    name, category_id = category.name, category.id
    image_name = category.image.name if category.image else None
    storage = category.image.storage
    _delete_guarded(category, code=ErrorCode.CATEGORY_IN_USE, label="Category")
    if image_name:
        transaction.on_commit(lambda: storage.delete(image_name))
    _audit(actor, "category_deleted", "category", category_id, f"Deleted category '{name}'.")


@transaction.atomic
def create_attribute_value(*, actor: Any, **data: Any) -> AttributeValue:
    data["value_number"] = _numeric_twin(data["attribute"], data["value_text"])
    value = AttributeValue.objects.create(**data)
    _audit(
        actor,
        "attribute_value_created",
        "attribute_value",
        value.id,
        f"Added value '{value.value_text}' to attribute '{value.attribute.name}'.",
    )
    return value


@transaction.atomic
def update_attribute_value(*, actor: Any, value: AttributeValue, **data: Any) -> AttributeValue:
    if "value_text" in data:
        data["value_number"] = _numeric_twin(value.attribute, data["value_text"])
    for field, item in data.items():
        setattr(value, field, item)
    value.save()
    _audit(actor, "attribute_value_updated", "attribute_value", value.id, f"Updated value '{value.value_text}'.")
    return value


def _numeric_twin(attribute: Attribute, value_text: str) -> Decimal | None:
    """Parse the numeric twin column for integer/decimal attributes (DATA_CONTRACT §6)."""
    if attribute.value_type == AttributeValueType.INTEGER:
        try:
            return Decimal(int(value_text))
        except (ValueError, InvalidOperation) as exc:
            raise InventoryError(
                "Value must be an integer for this attribute.", code=ErrorCode.ATTRIBUTE_VALUE_INVALID
            ) from exc
    if attribute.value_type == AttributeValueType.DECIMAL:
        try:
            return Decimal(value_text)
        except InvalidOperation as exc:
            raise InventoryError(
                "Value must be a decimal number for this attribute.", code=ErrorCode.ATTRIBUTE_VALUE_INVALID
            ) from exc
    if attribute.value_type == AttributeValueType.BOOLEAN and value_text not in ("true", "false"):
        raise InventoryError(
            "Value must be 'true' or 'false' for this attribute.", code=ErrorCode.ATTRIBUTE_VALUE_INVALID
        )
    return None


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------


def _require_leaf_category(category: Category) -> None:
    if category.product_type_id is None:
        raise LifecycleError(
            "Products can only be placed in a category bound to a product type.",
            code=ErrorCode.PRODUCT_CATEGORY_INVALID,
        )


@transaction.atomic
def create_product(*, actor: Any, **data: Any) -> Product:
    category: Category = data["category"]
    _require_leaf_category(category)
    data["product_type"] = category.product_type
    data["created_by"] = actor if getattr(actor, "is_authenticated", False) else None
    product = Product.objects.create(**data)
    _audit(actor, "product_created", "product", product.id, f"Created product '{product.name}' (draft).")
    return product


@transaction.atomic
def update_product(*, actor: Any, product: Product, **data: Any) -> Product:
    if "category" in data and data["category"].id != product.category_id:
        new_category: Category = data["category"]
        _require_leaf_category(new_category)
        if (
            new_category.product_type_id != product.product_type_id
            and product.variants.filter(coordinates__isnull=False).exists()
        ):
            raise LifecycleError(
                "Cannot move a product with variant coordinates to a category of a different product type.",
                code=ErrorCode.PRODUCT_CATEGORY_INVALID,
            )
        data["product_type"] = new_category.product_type
    for field, value in data.items():
        setattr(product, field, value)
    product.save()
    _audit(actor, "product_updated", "product", product.id, f"Updated product '{product.name}'.")
    return product


@transaction.atomic
def publish_product(*, actor: Any, product: Product) -> Product:
    if product.status == ProductStatus.PUBLISHED:
        raise LifecycleError("Product is already published.", code=ErrorCode.PRODUCT_STATUS_INVALID)
    blockers = []
    if not product.variants.filter(is_active=True).exists():
        blockers.append("at least one active variant is required")
    if not product.images.exists():
        blockers.append("at least one image is required")
    if blockers:
        raise LifecycleError(f"Cannot publish: {'; '.join(blockers)}.", code=ErrorCode.PRODUCT_PUBLISH_BLOCKED)
    product.status = ProductStatus.PUBLISHED
    if product.published_at is None:
        product.published_at = timezone.now()
    product.save(update_fields=["status", "published_at", "updated_at"])
    _audit(actor, "product_published", "product", product.id, f"Published product '{product.name}'.")
    return product


@transaction.atomic
def archive_product(*, actor: Any, product: Product) -> Product:
    if product.status != ProductStatus.PUBLISHED:
        raise LifecycleError("Only a published product can be archived.", code=ErrorCode.PRODUCT_STATUS_INVALID)
    product.status = ProductStatus.ARCHIVED
    product.save(update_fields=["status", "updated_at"])
    _audit(actor, "product_archived", "product", product.id, f"Archived product '{product.name}'.")
    return product


def delete_draft_product(*, actor: Any, product: Product) -> None:
    """Hard delete — drafts never published and without stock movements only."""
    if product.status != ProductStatus.DRAFT or product.published_at is not None:
        raise LifecycleError(
            "Only never-published drafts can be deleted; archive instead.",
            code=ErrorCode.PRODUCT_DELETE_BLOCKED,
        )
    if StockMovement.objects.filter(variant__product=product).exists():
        raise LifecycleError(
            "A product with stock history cannot be deleted; archive instead.",
            code=ErrorCode.PRODUCT_DELETE_BLOCKED,
        )
    name, product_id = product.name, product.id
    for image in product.images.all():
        _delete_image_files(image)
    product.delete()
    _audit(actor, "product_deleted", "product", product_id, f"Deleted draft product '{name}'.")


# ---------------------------------------------------------------------------
# Variants
# ---------------------------------------------------------------------------


def _coordinates_key(value_ids: list[str]) -> str:
    return "|".join(sorted(value_ids))


@transaction.atomic
def set_variant_coordinates(*, variant: ProductVariant, attribute_values: list[AttributeValue]) -> ProductVariant:
    """Replace a variant's coordinates and re-derive its coordinates_key."""
    seen_axes: set[str] = set()
    for value in attribute_values:
        attribute = value.attribute
        if not attribute.is_variant_axis:
            raise CoordinatesError(
                f"Attribute '{attribute.name}' is not a variant axis.",
                code=ErrorCode.VARIANT_COORDINATES_INVALID,
            )
        if attribute.product_type_id != variant.product.product_type_id:
            raise CoordinatesError(
                f"Attribute '{attribute.name}' does not belong to this product's type.",
                code=ErrorCode.VARIANT_COORDINATES_INVALID,
            )
        if str(attribute.id) in seen_axes:
            raise CoordinatesError(
                f"Attribute '{attribute.name}' appears more than once.",
                code=ErrorCode.VARIANT_COORDINATES_INVALID,
            )
        seen_axes.add(str(attribute.id))
    variant.coordinates.all().delete()
    VariantAttributeValue.objects.bulk_create(
        [
            VariantAttributeValue(variant=variant, attribute=value.attribute, attribute_value=value)
            for value in attribute_values
        ]
    )
    variant.coordinates_key = _coordinates_key([str(value.id) for value in attribute_values])
    if (
        ProductVariant.objects.filter(product=variant.product, coordinates_key=variant.coordinates_key)
        .exclude(pk=variant.pk)
        .exists()
    ):
        raise CoordinatesError(
            "Another variant of this product already uses this attribute combination.",
            code=ErrorCode.VARIANT_COORDINATES_TAKEN,
        )
    variant.save(update_fields=["coordinates_key", "updated_at"])
    return variant


@transaction.atomic
def create_variant(*, actor: Any, attribute_values: list[AttributeValue] | None = None, **data: Any) -> ProductVariant:
    data["sku"] = data["sku"].upper()
    # The row is inserted with its final coordinates_key, and the key is
    # checked first, with or without coordinates: a second coordinate-less
    # variant (key "") used to reach the uniq_variant_coordinates_per_product
    # index as a 500, and so did any variant created beside a coordinate-less
    # one, because every insert started at key "" (DEBUG_HISTORY.md 2026-09-27).
    coordinates_key = _coordinates_key([str(value.id) for value in attribute_values or []])
    if ProductVariant.objects.filter(product=data["product"], coordinates_key=coordinates_key).exists():
        raise CoordinatesError(
            "Another variant of this product already uses this attribute combination.",
            code=ErrorCode.VARIANT_COORDINATES_TAKEN,
        )
    if not data["product"].variants.exists():
        data["is_default"] = True  # first variant is always the default
    elif data.get("is_default"):
        data["product"].variants.filter(is_default=True).update(is_default=False)
    variant = ProductVariant.objects.create(coordinates_key=coordinates_key, **data)
    if attribute_values:
        set_variant_coordinates(variant=variant, attribute_values=attribute_values)
    _audit(actor, "variant_created", "variant", variant.id, f"Created variant '{variant.sku}'.")
    return variant


@transaction.atomic
def update_variant(
    *, actor: Any, variant: ProductVariant, attribute_values: list[AttributeValue] | None = None, **data: Any
) -> ProductVariant:
    if "sku" in data:
        data["sku"] = data["sku"].upper()
    if data.get("is_default"):
        variant.product.variants.exclude(pk=variant.pk).filter(is_default=True).update(is_default=False)
    for field, value in data.items():
        setattr(variant, field, value)
    variant.save()
    if attribute_values is not None:
        set_variant_coordinates(variant=variant, attribute_values=attribute_values)
    _audit(actor, "variant_updated", "variant", variant.id, f"Updated variant '{variant.sku}'.")
    return variant


def delete_variant(*, actor: Any, variant: ProductVariant) -> None:
    """Hard delete only while nothing references the variant; otherwise deactivate."""
    if variant.stock_movements.exists():
        raise LifecycleError(
            "A variant with stock history cannot be deleted; deactivate it instead.",
            code=ErrorCode.VARIANT_DELETE_BLOCKED,
        )
    sku, variant_id = variant.sku, variant.id
    try:
        variant.delete()
    except ProtectedError as exc:
        raise RecordInUseError(
            "Variant is referenced and cannot be deleted; deactivate it instead.",
            code=ErrorCode.VARIANT_DELETE_BLOCKED,
        ) from exc
    _audit(actor, "variant_deleted", "variant", variant_id, f"Deleted variant '{sku}'.")


# ---------------------------------------------------------------------------
# Specifications / images / related
# ---------------------------------------------------------------------------


@transaction.atomic
def set_product_attribute_values(
    *, actor: Any, product: Product, attribute_values: list[AttributeValue]
) -> list[ProductAttributeValue]:
    """Replace the product-level (non-variant-axis) attribute links wholesale."""
    for value in attribute_values:
        attribute = value.attribute
        if attribute.product_type_id != product.product_type_id:
            raise CoordinatesError(
                f"Attribute '{attribute.name}' does not belong to this product's type.",
                code=ErrorCode.VARIANT_COORDINATES_INVALID,
            )
        if attribute.is_variant_axis:
            raise CoordinatesError(
                f"Attribute '{attribute.name}' is a variant axis — set it on variants, not the product.",
                code=ErrorCode.VARIANT_COORDINATES_INVALID,
            )
    product.attribute_links.all().delete()
    links = ProductAttributeValue.objects.bulk_create(
        [
            ProductAttributeValue(product=product, attribute=value.attribute, attribute_value=value)
            for value in attribute_values
        ]
    )
    _audit(
        actor,
        "product_attributes_set",
        "product",
        product.id,
        f"Set {len(links)} attribute links on '{product.name}'.",
    )
    return links


@transaction.atomic
def set_specifications(*, actor: Any, product: Product, rows: list[dict[str, Any]]) -> list[ProductSpecification]:
    """Replace the product's spec sheet wholesale (bulk-set contract)."""
    seen_rows: set[tuple[str, str]] = set()
    for row in rows:
        pair = (row["group"], row["label"])
        if pair in seen_rows:
            raise InventoryError(
                f"Duplicate specification row: {row['group']} / {row['label']}.",
                code=ErrorCode.PRODUCT_SPEC_DUPLICATE,
            )
        seen_rows.add(pair)
    product.specifications.all().delete()
    specs = ProductSpecification.objects.bulk_create(
        [ProductSpecification(product=product, display_order=index, **row) for index, row in enumerate(rows)]
    )
    _audit(
        actor,
        "specifications_set",
        "product",
        product.id,
        f"Set {len(specs)} specification rows on '{product.name}'.",
    )
    return specs


@transaction.atomic
def add_image(*, actor: Any, product: Product, **data: Any) -> ProductImage:
    variant = data.get("variant")
    if variant is not None and variant.product_id != product.id:
        raise LifecycleError("Image variant must belong to the same product.", code=ErrorCode.IMAGE_VARIANT_MISMATCH)
    if not product.images.exists():
        data["is_primary"] = True
    elif data.get("is_primary"):
        product.images.filter(is_primary=True).update(is_primary=False)
    image = ProductImage.objects.create(product=product, **data)
    _audit(actor, "image_added", "product", product.id, f"Added image to '{product.name}'.")
    transaction.on_commit(lambda: _build_derivatives_quietly(image))
    return image


def image_derivative_name(name: str, width: int) -> str:
    """Storage name of an image's WebP copy at ``width`` pixels, beside the original."""
    stem, _extension = os.path.splitext(name)
    return f"{stem}_w{width}.webp"


def build_image_derivatives(image: ProductImage, *, force: bool = False) -> int:
    """Write the fixed-width WebP copies of a product image that are missing
    (all of them with ``force``); returns how many were written.

    Only widths narrower than the original are made, so ``?w=`` never
    upscales; the image stream falls back to the original otherwise. Photo
    orientation from EXIF is applied first. Nothing is stored in the database:
    the names are derived from the original's (``image_derivative_name``).
    """
    storage = image.image.storage
    written = 0
    with image.image.open("rb") as handle, Image.open(handle) as opened:
        source = ImageOps.exif_transpose(opened)
        if source.mode not in ("RGB", "RGBA"):
            source = source.convert("RGBA" if "A" in source.getbands() else "RGB")
        for width in IMAGE_DERIVATIVE_WIDTHS:
            if width >= source.width:
                continue
            name = image_derivative_name(image.image.name, width)
            if storage.exists(name):
                if not force:
                    continue
                storage.delete(name)
            resized = source.resize((width, max(1, round(source.height * width / source.width))), Image.LANCZOS)
            buffer = io.BytesIO()
            resized.save(buffer, "WEBP", quality=IMAGE_DERIVATIVE_QUALITY)
            storage.save(name, ContentFile(buffer.getvalue()))
            written += 1
    return written


def _build_derivatives_quietly(image: ProductImage) -> None:
    """After an upload commits: a failed resize never fails the upload (the
    original is served meanwhile; ``build_image_derivatives`` the command
    retries)."""
    try:
        build_image_derivatives(image)
    except Exception:  # Pillow raises many types; the upload already succeeded
        logger.exception("inventory: image derivatives failed for %s", image.pk)


def _delete_image_files(image: ProductImage) -> None:
    """Delete a product image's file and its WebP copies from storage."""
    storage, name = image.image.storage, image.image.name
    image.image.delete(save=False)
    for width in IMAGE_DERIVATIVE_WIDTHS:
        storage.delete(image_derivative_name(name, width))


@transaction.atomic
def update_image(*, actor: Any, image: ProductImage, **data: Any) -> ProductImage:
    if data.get("is_primary"):
        image.product.images.exclude(pk=image.pk).filter(is_primary=True).update(is_primary=False)
    for field, value in data.items():
        setattr(image, field, value)
    image.save()
    _audit(actor, "image_updated", "product", image.product_id, f"Updated image on '{image.product.name}'.")
    return image


@transaction.atomic
def delete_image(*, actor: Any, image: ProductImage) -> None:
    product = image.product
    if product.status == ProductStatus.PUBLISHED and product.images.count() == 1:
        raise LifecycleError(
            "A published product must keep at least one image.", code=ErrorCode.PRODUCT_PUBLISH_BLOCKED
        )
    was_primary = image.is_primary
    _delete_image_files(image)
    image.delete()
    if was_primary:
        replacement = product.images.order_by("display_order").first()
        if replacement is not None:
            replacement.is_primary = True
            replacement.save(update_fields=["is_primary", "updated_at"])
    _audit(actor, "image_deleted", "product", product.id, f"Deleted image from '{product.name}'.")


def link_related(*, actor: Any, from_product: Product, to_product: Product, relation: str) -> RelatedProduct:
    if from_product.id == to_product.id:
        raise InventoryError("A product cannot relate to itself.", code=ErrorCode.RELATED_SELF_LINK)
    if RelatedProduct.objects.filter(from_product=from_product, to_product=to_product).exists():
        raise InventoryError("These products are already linked.", code=ErrorCode.RELATED_DUPLICATE)
    link = RelatedProduct.objects.create(from_product=from_product, to_product=to_product, relation=relation)
    _audit(
        actor,
        "related_linked",
        "product",
        from_product.id,
        f"Linked '{to_product.name}' as {relation} of '{from_product.name}'.",
    )
    return link


def unlink_related(*, actor: Any, link: RelatedProduct) -> None:
    from_id = link.from_product_id
    summary = f"Unlinked '{link.to_product.name}' from '{link.from_product.name}'."
    link.delete()
    _audit(actor, "related_unlinked", "product", from_id, summary)


# ---------------------------------------------------------------------------
# Stock ledger
# ---------------------------------------------------------------------------


@transaction.atomic
def record_stock_movement(
    *,
    actor: Any,
    variant: ProductVariant,
    quantity: int,
    reason: str,
    reference: str = "",
    note: str = "",
) -> StockMovement:
    """Append one ledger row under a row lock; oversell-guarded (DATA_CONTRACT §12)."""
    if quantity == 0:
        raise StockError("Quantity must not be zero.", code=ErrorCode.STOCK_QUANTITY_INVALID)
    locked = ProductVariant.objects.select_for_update().get(pk=variant.pk)
    new_level = locked.stock_cached + quantity
    if new_level < 0:
        raise StockError(
            f"Insufficient stock: {locked.stock_cached} on hand, {-quantity} requested.",
            code=ErrorCode.STOCK_INSUFFICIENT,
        )
    movement = StockMovement.objects.create(
        variant=locked,
        quantity=quantity,
        balance_after=new_level,
        reason=reason,
        reference=reference,
        note=note,
        created_by=actor if getattr(actor, "is_authenticated", False) else None,
    )
    locked.stock_cached = new_level
    locked.save(update_fields=["stock_cached", "updated_at"])
    if getattr(actor, "is_authenticated", False):
        _audit(
            actor,
            "stock_movement_recorded",
            "variant",
            locked.id,
            f"{'+' if quantity > 0 else ''}{quantity} {reason} on '{locked.sku}' (now {new_level}).",
        )
    return movement


def consume_stock_for_sale(*, variant: ProductVariant, quantity: int, order_reference: str) -> StockMovement:
    """Order placement hook (called by the orders app): consume stock atomically."""
    return record_stock_movement(
        actor=None,
        variant=variant,
        quantity=-abs(quantity),
        reason=StockMovementReason.SALE,
        reference=order_reference,
    )


def restore_stock(*, variant: ProductVariant, quantity: int, order_reference: str) -> StockMovement:
    """Cancellation/return hook (called by the orders app): restore stock atomically."""
    return record_stock_movement(
        actor=None,
        variant=variant,
        quantity=abs(quantity),
        reason=StockMovementReason.CANCELLATION_RETURN,
        reference=order_reference,
    )


def rebuild_stock_cache(*, variant: ProductVariant | None = None) -> int:
    """Recompute ``stock_cached`` and every row's ``balance_after`` from the ledger.

    Both are derived state (DATA_CONTRACT "Derived / cached values"); exposed via
    ``python manage.py rebuild_stock_cache``. Returns how many variants needed a
    correction.

    Each variant is repaired inside its own transaction, holding the same row
    lock ``record_stock_movement`` takes. The old version read the sum and wrote
    the cache without a lock, so a movement recorded between the two was
    overwritten by the repair itself (ROADMAP.md §3.7). Rows are walked in
    ``(created_at, id)`` order, the ledger's order.
    """
    queryset = ProductVariant.objects.all() if variant is None else ProductVariant.objects.filter(pk=variant.pk)
    corrected = 0
    for variant_id in queryset.values_list("pk", flat=True).iterator():
        with transaction.atomic():
            locked = ProductVariant.objects.select_for_update().get(pk=variant_id)
            running = 0
            stale: list[StockMovement] = []
            for movement in locked.stock_movements.order_by("created_at", "id").only(
                "id", "quantity", "balance_after"
            ):
                running += movement.quantity
                if movement.balance_after != running:
                    movement.balance_after = running
                    stale.append(movement)
            if stale:
                StockMovement.objects.bulk_update(stale, ["balance_after"])
            cache_drifted = locked.stock_cached != running
            if cache_drifted:
                ProductVariant.objects.filter(pk=locked.pk).update(stock_cached=running)
            if stale or cache_drifted:
                corrected += 1
    return corrected


def record_product_view(*, product_id: uuid.UUID) -> None:
    """Add one to today's (Nepal time) view count for a product.

    Identity-free by design: only the product, the day and the running total
    are stored. The increment is a single ``UPDATE … SET count = count + 1``;
    the day's first view inserts the row, and a concurrent first view that
    loses the insert race falls back to the increment.
    """
    day = nepal_today()
    if ProductViewDaily.objects.filter(product_id=product_id, day=day).update(count=F("count") + 1):
        return
    try:
        with transaction.atomic():
            ProductViewDaily.objects.create(product_id=product_id, day=day, count=1)
    except IntegrityError:
        ProductViewDaily.objects.filter(product_id=product_id, day=day).update(count=F("count") + 1)


@transaction.atomic
def refresh_product_rating(
    *, product_id: uuid.UUID, read_summary: Callable[[uuid.UUID], tuple[Decimal | None, int]]
) -> None:
    """Rewrite a product's rating copy from its owner's current review summary.

    The customers app owns reviews and calls this after any change that can
    move the published set; ``read_summary`` is its selector, so this app never
    imports customers. The product row is locked before the summary is read,
    so two moderations committing together cannot leave a stale average: the
    second waits, then reads what the first committed. ``QuerySet.update`` keeps
    ``updated_at`` untouched, since a new review is not an edit of the product.
    """
    if not list(Product.objects.select_for_update().filter(pk=product_id).values_list("pk", flat=True)):
        return
    average, count = read_summary(product_id)
    Product.objects.filter(pk=product_id).update(rating_average=average, rating_count=count)


def snapshot_stock_at_risk(*, day: date | None = None) -> StockRiskSnapshot:
    """Record the live stock-at-risk count as the closing figure for ``day`` (default: today, Nepal time).

    Run once a day late in the evening (``snapshot_stock_at_risk``). A re-run
    on the same day overwrites that day's figure, so the last run wins.
    """
    snapshot, _ = StockRiskSnapshot.objects.update_or_create(
        day=day or nepal_today(), defaults={"count": count_stock_at_risk()}
    )
    return snapshot
