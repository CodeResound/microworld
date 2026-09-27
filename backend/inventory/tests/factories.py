"""Shared test fixtures for the inventory app tests (plain helper functions)."""

from __future__ import annotations

import io
from decimal import Decimal
from typing import Any

from authenticate import services as auth_services
from authenticate.constants import AuthorityType
from django.core.files.uploadedfile import SimpleUploadedFile
from django_otp.plugins.otp_totp.models import TOTPDevice
from PIL import Image

from inventory import services
from inventory.constants import AttributeValueType, StockMovementReason
from inventory.models import (
    Attribute,
    AttributeValue,
    Brand,
    Category,
    Department,
    Product,
    ProductImage,
    ProductType,
    ProductVariant,
)

STRONG_PW = "Str0ng-Passphrase-17"


def make_user(username: str, authority: str = AuthorityType.ADMIN) -> Any:
    user = auth_services.create_account(
        username=username,
        password=STRONG_PW,
        authority_type=authority,
        provisioned_via="admin_created",
        must_change_password=False,
        display_name="U",
    )
    if authority == AuthorityType.SUPERADMIN:
        # An enrolled owner: the API holds a superadmin with no confirmed
        # authenticator at the MFA enrolment gate (authenticate SECURITY.md §9).
        TOTPDevice.objects.create(user=user, name="default", confirmed=True)
    return user


def token_for(user: Any) -> str:
    session, _ = auth_services.issue_session(user=user, device_id=f"t-{user.username}")
    return auth_services.build_access_token(user, session, must_change_password=False)


def png_bytes(color: str = "red") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), color).save(buffer, format="PNG")
    return buffer.getvalue()


def uploaded_png(name: str = "test.png") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, png_bytes(), content_type="image/png")


def make_taxonomy() -> dict[str, Any]:
    """Department → leaf category (+type with RAM axis & Panel non-axis attribute) + brand."""
    department = Department.objects.create(name="Computing", slug="computing", display_order=1)
    product_type = ProductType.objects.create(name="Laptop")
    category = Category.objects.create(
        department=department, product_type=product_type, name="Laptops", slug="laptops"
    )
    brand = Brand.objects.create(name="Asus", slug="asus")
    ram = Attribute.objects.create(
        product_type=product_type,
        name="RAM",
        code="ram",
        value_type=AttributeValueType.INTEGER,
        unit="GB",
        is_filterable=True,
        is_variant_axis=True,
    )
    ram_16 = AttributeValue.objects.create(attribute=ram, value_text="16", value_number=Decimal("16"))
    ram_32 = AttributeValue.objects.create(attribute=ram, value_text="32", value_number=Decimal("32"))
    panel = Attribute.objects.create(
        product_type=product_type,
        name="Panel",
        code="panel",
        value_type=AttributeValueType.TEXT,
        is_filterable=True,
        is_variant_axis=False,
    )
    panel_ips = AttributeValue.objects.create(attribute=panel, value_text="IPS")
    return {
        "department": department,
        "product_type": product_type,
        "category": category,
        "brand": brand,
        "ram": ram,
        "ram_16": ram_16,
        "ram_32": ram_32,
        "panel": panel,
        "panel_ips": panel_ips,
    }


def make_product(
    taxonomy: dict[str, Any],
    actor: Any,
    *,
    name: str = "Zephyrus G14",
    slug: str = "zephyrus-g14",
    price: str = "250000.00",
    sku: str = "ZEP-G14-16",
    stock: int = 10,
    publish: bool = True,
    ram_value: AttributeValue | None = None,
) -> tuple[Product, ProductVariant]:
    product = services.create_product(
        actor=actor,
        name=name,
        slug=slug,
        brand=taxonomy["brand"],
        category=taxonomy["category"],
    )
    variant = services.create_variant(
        actor=actor,
        product=product,
        sku=sku,
        price=Decimal(price),
        attribute_values=[ram_value or taxonomy["ram_16"]],
    )
    ProductImage.objects.create(
        product=product,
        image=uploaded_png(f"{slug}.png"),
        alt_text=f"{name} front",
        is_primary=True,
    )
    if stock:
        services.record_stock_movement(
            actor=actor,
            variant=variant,
            quantity=stock,
            reason=StockMovementReason.INITIAL,
        )
    if publish:
        services.publish_product(actor=actor, product=product)
    variant.refresh_from_db()
    product.refresh_from_db()
    return product, variant
