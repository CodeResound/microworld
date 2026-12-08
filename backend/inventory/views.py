"""Thin views for the inventory app (§6).

Admin surfaces use the interim staff check (§9); public storefront surfaces
are explicitly `AllowAny` with their own scoped throttles and only ever see
published/active records. All business logic lives in ``services.py``; all
query logic in ``selectors.py``. Domain errors (`InventoryError`) translate
onto the standard error envelope here.
"""

from __future__ import annotations

import re
import uuid
from decimal import Decimal
from typing import Any

from authenticate.authentication import OptionalStaffJWTAuthentication
from core.pagination import StandardPagination
from core.permissions import require_superadmin
from core.querying import parse_date_window
from core.responses import PublicCacheMixin, error_response, success_response
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import QuerySet
from django.http import FileResponse
from rest_framework import status
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle, SimpleRateThrottle
from rest_framework.views import APIView

from inventory import selectors, services
from inventory.constants import (
    CURATED_ORDERING,
    IMAGE_DERIVATIVE_WIDTHS,
    PUBLIC_ORDERINGS,
    PUBLIC_QUERY_MAX_LENGTH,
    PUBLIC_RELEASE_YEARS_MAX,
    PUBLIC_VALUES_MAX,
    ErrorCode,
    ProductStatus,
    StockMovementReason,
)
from inventory.exceptions import InventoryError, RecordInUseError, StockError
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
    RelatedProduct,
)
from inventory.serializers import (
    AttributeSerializer,
    AttributeValueSerializer,
    AutocompleteProductSerializer,
    BrandPublicSerializer,
    BrandSerializer,
    CategorySerializer,
    DepartmentNavSerializer,
    DepartmentSerializer,
    ImageReadSerializer,
    ImageUpdateSerializer,
    ImageUploadSerializer,
    ListingFacetsSerializer,
    ProductAdminDetailSerializer,
    ProductAdminListSerializer,
    ProductAttributeSetSerializer,
    ProductCardSerializer,
    ProductDetailPublicSerializer,
    ProductTypeSerializer,
    ProductWriteSerializer,
    RelatedLinkCreateSerializer,
    RelatedLinkSerializer,
    SpecificationRowSerializer,
    StockMovementCreateSerializer,
    StockMovementReadSerializer,
    VariantAdminReadSerializer,
    VariantWriteSerializer,
)
from inventory.validators import parse_decimal_bound, parse_uuid, validate_query_text

# Media stream caching: a public image may sit in any cache for a day (its URL
# is versioned or immutable); a staff preview of something the storefront does
# not show must never be stored by a shared cache.
PUBLIC_MEDIA_CACHE_CONTROL = "public, max-age=86400"
PREVIEW_MEDIA_CACHE_CONTROL = "private, no-store"


def _require_staff(request: Request) -> None:
    """Interim access check (§9): inventory admin surfaces are staff-only."""
    if not request.user.is_authenticated:
        raise NotAuthenticated("Authentication required.")
    if not request.user.is_staff:
        raise PermissionDenied("Staff access required.")


def _domain_error(exc: InventoryError) -> Response:
    """Map a domain error onto the standard envelope with a stable code."""
    http = status.HTTP_400_BAD_REQUEST
    if isinstance(exc, RecordInUseError):
        http = status.HTTP_409_CONFLICT
    if isinstance(exc, StockError) and exc.code == ErrorCode.STOCK_INSUFFICIENT:
        http = status.HTTP_409_CONFLICT
    if exc.code == ErrorCode.VARIANT_DELETE_BLOCKED:
        http = status.HTTP_409_CONFLICT
    return error_response(exc.code, exc.message, details=exc.details or None, http_status=http)


def _get_or_404(model: type, pk: str) -> Any:
    return _get_from_or_404(model.objects.all(), pk)


def _get_from_or_404(queryset: QuerySet, pk: str) -> Any:
    """One row of ``queryset`` by primary key, keeping its annotations, or a 404."""
    try:
        uuid.UUID(str(pk))
    except (ValueError, TypeError) as exc:
        raise NotFound from exc
    instance = queryset.filter(pk=pk).first()
    if instance is None:
        raise NotFound
    return instance


def _uuid_param(request: Request, key: str) -> uuid.UUID | None:
    """An optional UUID query parameter; a malformed one is a 400 VALIDATION_ERROR, never a 500."""
    raw = request.query_params.get(key)
    if not raw:
        return None
    try:
        return parse_uuid(raw)
    except DjangoValidationError as exc:
        raise ValidationError({key: exc.messages}) from exc


def _checked_text(params: Any, key: str, errors: dict[str, list[str]], *, max_length: int | None = None) -> str:
    """A text query parameter run through ``validate_query_text``; on failure the
    message goes to ``errors[key]`` and an empty string comes back."""
    try:
        return validate_query_text(params.get(key, ""), max_length=max_length)
    except DjangoValidationError as exc:
        errors[key] = exc.messages
        return ""


def _parse_bool(raw: str | None) -> bool | None:
    """``true``/``1`` → True, ``false``/``0`` → False, absent → None; anything else raises ValueError."""
    if raw is None or raw == "":
        return None
    lowered = raw.lower()
    if lowered in ("true", "1"):
        return True
    if lowered in ("false", "0"):
        return False
    raise ValueError(raw)


def _checked_flag(params: Any, key: str, errors: dict[str, list[str]]) -> bool | None:
    """A boolean query parameter through ``_parse_bool``, the one parser every list uses;
    an unrecognised value goes to ``errors[key]`` (a 400) instead of silently meaning false."""
    try:
        return _parse_bool(params.get(key))
    except ValueError:
        errors[key] = ["Must be 'true' or 'false' (or '1' / '0')."]
        return None


def _is_staff(request: Request) -> bool:
    return bool(request.user.is_authenticated and request.user.is_staff)


class ListingSearchThrottle(ScopedRateThrottle):
    """The ``storefront_search`` bucket, spent only by listing requests that carry ``?q=``.

    A listing search runs the substring match, possibly the fuzzy fallback and
    the facets over it, so it counts against the search rate as well as
    ``storefront_read``; a plain browse spends only the read bucket. The bucket
    is shared with autocomplete (same scope, same per-IP key).
    """

    search_scope = "storefront_search"

    def allow_request(self, request: Request, view: Any) -> bool:
        if not request.query_params.get("q", "").strip():
            return True
        self.scope = self.search_scope
        self.rate = self.get_rate()
        self.num_requests, self.duration = self.parse_rate(self.rate)
        return SimpleRateThrottle.allow_request(self, request, view)


# ---------------------------------------------------------------------------
# Admin — taxonomy (Department / Category / Brand / ProductType / Attribute /
# AttributeValue share one thin CRUD shape, parameterized per resource)
# ---------------------------------------------------------------------------


class _TaxonomyListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    model: type
    serializer_class: type
    entity_type: str

    def base_queryset(self) -> QuerySet:
        """The resource's admin selector, carrying any count annotations its serializer reads."""
        return self.model.objects.all()

    def get_queryset(self, request: Request) -> QuerySet:
        return self.base_queryset()

    def get(self, request: Request) -> Response:
        _require_staff(request)
        rows = self.get_queryset(request)
        return success_response(self.serializer_class(rows, many=True).data)

    def post(self, request: Request) -> Response:
        _require_staff(request)
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            if self.entity_type == "category":
                instance = services.create_category(actor=request.user, **serializer.validated_data)
            elif self.entity_type == "attribute_value":
                instance = services.create_attribute_value(actor=request.user, **serializer.validated_data)
            else:
                instance = services.create_taxonomy_record(
                    actor=request.user,
                    model=self.model,
                    entity_type=self.entity_type,
                    **serializer.validated_data,
                )
        except InventoryError as exc:
            return _domain_error(exc)
        # Re-read through the selector so the response carries the same counts as the list.
        instance = self.base_queryset().get(pk=instance.pk)
        return success_response(self.serializer_class(instance).data, http_status=status.HTTP_201_CREATED)


class _TaxonomyDetailView(APIView):
    permission_classes = [IsAuthenticated]
    model: type
    serializer_class: type
    entity_type: str

    def base_queryset(self) -> QuerySet:
        """The resource's admin selector, carrying any count annotations its serializer reads."""
        return self.model.objects.all()

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        return success_response(self.serializer_class(_get_from_or_404(self.base_queryset(), pk)).data)

    def patch(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        instance = _get_or_404(self.model, pk)
        serializer = self.serializer_class(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            if self.entity_type == "category":
                instance = services.update_category(actor=request.user, category=instance, **serializer.validated_data)
            elif self.entity_type == "attribute_value":
                instance = services.update_attribute_value(
                    actor=request.user, value=instance, **serializer.validated_data
                )
            else:
                instance = services.update_taxonomy_record(
                    actor=request.user,
                    instance=instance,
                    entity_type=self.entity_type,
                    **serializer.validated_data,
                )
        except InventoryError as exc:
            return _domain_error(exc)
        instance = self.base_queryset().get(pk=instance.pk)
        return success_response(self.serializer_class(instance).data)

    def delete(self, request: Request, pk: str) -> Response:
        # Taxonomy is the structure the whole catalogue hangs off: superadmin only
        # (registry `requires_superadmin`). This one handler covers six endpoints.
        require_superadmin(request)
        instance = _get_or_404(self.model, pk)
        try:
            if self.entity_type == "category":
                services.delete_category(actor=request.user, category=instance)
            else:
                services.delete_taxonomy_record(actor=request.user, instance=instance, entity_type=self.entity_type)
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(message="Deleted.", http_status=status.HTTP_200_OK)


class DepartmentAdminView(_TaxonomyListCreateView):
    model, serializer_class, entity_type = Department, DepartmentSerializer, "department"

    def base_queryset(self) -> QuerySet:
        return selectors.get_departments_admin()


class DepartmentAdminDetailView(_TaxonomyDetailView):
    model, serializer_class, entity_type = Department, DepartmentSerializer, "department"


class CategoryAdminView(_TaxonomyListCreateView):
    model, serializer_class, entity_type = Category, CategorySerializer, "category"

    def base_queryset(self) -> QuerySet:
        return selectors.get_categories_admin()


class CategoryAdminDetailView(_TaxonomyDetailView):
    model, serializer_class, entity_type = Category, CategorySerializer, "category"

    def base_queryset(self) -> QuerySet:
        return selectors.get_categories_admin()


class BrandAdminView(_TaxonomyListCreateView):
    model, serializer_class, entity_type = Brand, BrandSerializer, "brand"

    def base_queryset(self) -> QuerySet:
        return selectors.get_brands_admin()


class BrandAdminDetailView(_TaxonomyDetailView):
    model, serializer_class, entity_type = Brand, BrandSerializer, "brand"

    def base_queryset(self) -> QuerySet:
        return selectors.get_brands_admin()


class ProductTypeAdminView(_TaxonomyListCreateView):
    model, serializer_class, entity_type = ProductType, ProductTypeSerializer, "product_type"

    def base_queryset(self) -> QuerySet:
        return selectors.get_product_types_admin()


class ProductTypeAdminDetailView(_TaxonomyDetailView):
    model, serializer_class, entity_type = ProductType, ProductTypeSerializer, "product_type"


class AttributeAdminView(_TaxonomyListCreateView):
    model, serializer_class, entity_type = Attribute, AttributeSerializer, "attribute"

    def base_queryset(self) -> QuerySet:
        return selectors.get_attributes_admin()

    def get_queryset(self, request: Request) -> QuerySet:
        product_type_id = _uuid_param(request, "product_type")
        if product_type_id:
            return selectors.get_attributes_for_type(product_type_id)
        return self.base_queryset()


class AttributeAdminDetailView(_TaxonomyDetailView):
    model, serializer_class, entity_type = Attribute, AttributeSerializer, "attribute"


class AttributeValueAdminView(_TaxonomyListCreateView):
    model, serializer_class, entity_type = AttributeValue, AttributeValueSerializer, "attribute_value"

    def base_queryset(self) -> QuerySet:
        return selectors.get_attribute_values_admin()

    def get_queryset(self, request: Request) -> QuerySet:
        return selectors.get_attribute_values_admin(attribute_id=_uuid_param(request, "attribute"))


class AttributeValueAdminDetailView(_TaxonomyDetailView):
    model, serializer_class, entity_type = AttributeValue, AttributeValueSerializer, "attribute_value"

    def base_queryset(self) -> QuerySet:
        return selectors.get_attribute_values_admin()


# ---------------------------------------------------------------------------
# Admin — products
# ---------------------------------------------------------------------------


class ProductAdminView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        params = request.query_params
        category = None
        category_id = params.get("category")
        if category_id:
            category = _get_or_404(Category, category_id)
        errors: dict[str, list[str]] = {}
        is_featured = _checked_flag(params, "featured", errors)
        # Text reaches a query only after validate_query_text: a NUL byte is a
        # PostgreSQL DataError (500) otherwise (DEBUG_HISTORY.md 2026-09-27).
        query = _checked_text(params, "q", errors).strip()
        product_status = params.get("status") or None
        if product_status and product_status not in ProductStatus.values:
            errors["status"] = [f"Must be one of: {', '.join(ProductStatus.values)}."]
        ordering = params.get("ordering", "-created_at")
        if ordering not in selectors.ADMIN_PRODUCT_ORDERING:
            errors["ordering"] = [f"Must be one of: {', '.join(selectors.ADMIN_PRODUCT_ORDERING)}."]
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        rows = selectors.list_products_admin(
            status=product_status,
            category=category,
            brand_id=_uuid_param(request, "brand"),
            query=query,
            is_featured=is_featured,
            ordering=ordering,
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(ProductAdminListSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        _require_staff(request)
        serializer = ProductWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            product = services.create_product(actor=request.user, **serializer.validated_data)
        except InventoryError as exc:
            return _domain_error(exc)
        detail = selectors.get_product_admin(product.id)
        return success_response(ProductAdminDetailSerializer(detail).data, http_status=status.HTTP_201_CREATED)


class ProductAdminDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        product = selectors.get_product_admin(pk)
        if product is None:
            raise NotFound
        return success_response(ProductAdminDetailSerializer(product).data)

    def patch(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        product = _get_or_404(Product, pk)
        serializer = ProductWriteSerializer(product, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            services.update_product(actor=request.user, product=product, **serializer.validated_data)
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(ProductAdminDetailSerializer(selectors.get_product_admin(pk)).data)

    def delete(self, request: Request, pk: str) -> Response:
        require_superadmin(request)
        product = _get_or_404(Product, pk)
        try:
            services.delete_draft_product(actor=request.user, product=product)
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(message="Deleted.")


class ProductPublishView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        product = _get_or_404(Product, pk)
        try:
            services.publish_product(actor=request.user, product=product)
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(ProductAdminDetailSerializer(selectors.get_product_admin(pk)).data)


class ProductArchiveView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        product = _get_or_404(Product, pk)
        try:
            services.archive_product(actor=request.user, product=product)
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(ProductAdminDetailSerializer(selectors.get_product_admin(pk)).data)


class ProductSpecificationSetView(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        product = _get_or_404(Product, pk)
        serializer = SpecificationRowSerializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        try:
            services.set_specifications(actor=request.user, product=product, rows=serializer.validated_data)
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(ProductAdminDetailSerializer(selectors.get_product_admin(pk)).data)


class ProductAttributeSetView(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        product = _get_or_404(Product, pk)
        serializer = ProductAttributeSetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data["attribute_value_ids"]
        try:
            services.set_product_attribute_values(actor=request.user, product=product, attribute_values=values)
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(ProductAdminDetailSerializer(selectors.get_product_admin(pk)).data)


class RelatedProductView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        product = _get_or_404(Product, pk)
        serializer = RelatedLinkCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        to_product = _get_or_404(Product, str(serializer.validated_data["to_product"]))
        try:
            link = services.link_related(
                actor=request.user,
                from_product=product,
                to_product=to_product,
                relation=serializer.validated_data["relation"],
            )
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(RelatedLinkSerializer(link).data, http_status=status.HTTP_201_CREATED)


class RelatedProductDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        link = _get_or_404(RelatedProduct, pk)
        services.unlink_related(actor=request.user, link=link)
        return success_response(message="Unlinked.")


# ---------------------------------------------------------------------------
# Admin — variants / images / stock
# ---------------------------------------------------------------------------


class VariantCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        product = _get_or_404(Product, pk)
        serializer = VariantWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        attribute_values = data.pop("attribute_value_ids", None)
        try:
            variant = services.create_variant(
                actor=request.user, product=product, attribute_values=attribute_values, **data
            )
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(
            VariantAdminReadSerializer(selectors.get_variant_admin(variant.id)).data,
            http_status=status.HTTP_201_CREATED,
        )


class VariantListView(APIView):
    """GET /api/v1/inventory/variants/ — every variant, searchable and filterable (staff)."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        params = request.query_params
        errors: dict[str, list[str]] = {}
        flags = {key: _checked_flag(params, key, errors) for key in ("active", "on_offer")}
        query = _checked_text(params, "q", errors).strip()
        product_status = params.get("product_status") or None
        if product_status and product_status not in ProductStatus.values:
            errors["product_status"] = [f"Must be one of: {', '.join(ProductStatus.values)}."]
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        rows = selectors.list_variants_admin(
            query=query,
            is_active=flags.get("active"),
            product_status=product_status,
            on_offer=bool(flags.get("on_offer")),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(VariantAdminReadSerializer(page, many=True).data)


class VariantDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        variant = _get_or_404(ProductVariant, pk)
        return success_response(VariantAdminReadSerializer(selectors.get_variant_admin(variant.pk)).data)

    def patch(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        variant = _get_or_404(ProductVariant, pk)
        serializer = VariantWriteSerializer(variant, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        attribute_values = data.pop("attribute_value_ids", None)
        try:
            services.update_variant(actor=request.user, variant=variant, attribute_values=attribute_values, **data)
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(VariantAdminReadSerializer(selectors.get_variant_admin(pk)).data)

    def delete(self, request: Request, pk: str) -> Response:
        require_superadmin(request)
        variant = _get_or_404(ProductVariant, pk)
        try:
            services.delete_variant(actor=request.user, variant=variant)
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(message="Deleted.")


class ProductImageView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        product = _get_or_404(Product, pk)
        serializer = ImageUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            image = services.add_image(actor=request.user, product=product, **serializer.validated_data)
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(ImageReadSerializer(image).data, http_status=status.HTTP_201_CREATED)


class ProductImageDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        image = _get_or_404(ProductImage, pk)
        serializer = ImageUpdateSerializer(image, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        image = services.update_image(actor=request.user, image=image, **serializer.validated_data)
        return success_response(ImageReadSerializer(image).data)

    def delete(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        image = _get_or_404(ProductImage, pk)
        try:
            services.delete_image(actor=request.user, image=image)
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(message="Deleted.")


class StockMovementView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        variant = _get_or_404(ProductVariant, pk)
        errors: dict[str, list[str]] = {}
        reason = request.query_params.get("reason") or None
        if reason and reason not in StockMovementReason.values:
            errors["reason"] = [f"Must be one of: {', '.join(StockMovementReason.values)}."]
        window, window_errors = parse_date_window(request.query_params, allow_fiscal_year=False)
        errors.update(window_errors)
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        rows = selectors.list_stock_movements(variant, reason=reason, **window)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(StockMovementReadSerializer(page, many=True).data)

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        variant = _get_or_404(ProductVariant, pk)
        serializer = StockMovementCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            movement = services.record_stock_movement(actor=request.user, variant=variant, **serializer.validated_data)
        except InventoryError as exc:
            return _domain_error(exc)
        return success_response(StockMovementReadSerializer(movement).data, http_status=status.HTTP_201_CREATED)


class LowStockView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        rows = selectors.list_low_stock_variants()
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(VariantAdminReadSerializer(page, many=True).data)


# ---------------------------------------------------------------------------
# Public storefront
# ---------------------------------------------------------------------------


class StorefrontNavView(PublicCacheMixin, APIView):
    """Public navigation: active departments with their active category trees."""

    authentication_classes: list = []  # public: a sent token is ignored, never refused
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_read"

    def get(self, request: Request) -> Response:
        rows = selectors.get_departments_public()
        return success_response(DepartmentNavSerializer(rows, many=True).data)


class BrandDetailPublicView(PublicCacheMixin, APIView):
    """One active brand by slug: the header of a brand's filtered listing."""

    authentication_classes: list = []  # public: a sent token is ignored, never refused
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_read"

    def get(self, request: Request, slug: str) -> Response:
        brand = selectors.get_brand_by_slug_public(slug)
        if brand is None:
            raise NotFound
        return success_response(BrandPublicSerializer(brand).data)


class BrandListPublicView(PublicCacheMixin, APIView):
    authentication_classes: list = []  # public: a sent token is ignored, never refused
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_read"

    def get(self, request: Request) -> Response:
        return success_response(BrandPublicSerializer(selectors.get_brands_public(), many=True).data)


def _parse_public_filters(request: Request) -> tuple[dict[str, Any], str | None, dict[str, list[str]]]:
    """Validate the storefront listing params; returns (filters, ordering, field errors)."""
    params = request.query_params
    kwargs: dict[str, Any] = {}
    errors: dict[str, list[str]] = {}
    category = None
    # Text reaches a query only after validate_query_text: a NUL byte is a
    # PostgreSQL DataError (500) otherwise (DEBUG_HISTORY.md 2026-09-27).
    category_slug = _checked_text(params, "category", errors)
    if category_slug:
        category = selectors.get_category_by_slug_public(category_slug)
        if category is None:
            errors["category"] = ["Unknown category."]
    kwargs["category"] = category
    department_slug = _checked_text(params, "department", errors)
    if department_slug:
        kwargs["department"] = selectors.get_department_by_slug_public(department_slug)
        if kwargs["department"] is None:
            errors["department"] = ["Unknown department."]
    for key in ("release_year", "release_year_min"):
        raw = params.get(key)
        if raw:
            if raw.isdigit() and 1900 <= int(raw) <= 2999:
                kwargs[key] = int(raw)
            else:
                errors[key] = ["Must be a four-digit year."]
    raw_years = params.get("release_years", "")
    if raw_years:
        chunks = [chunk.strip() for chunk in raw_years.split(",") if chunk.strip()]
        if not all(chunk.isdigit() and 1900 <= int(chunk) <= 2999 for chunk in chunks):
            errors["release_years"] = ["Must be a comma-separated list of four-digit years."]
        elif len(set(chunks)) > PUBLIC_RELEASE_YEARS_MAX:
            errors["release_years"] = [f"At most {PUBLIC_RELEASE_YEARS_MAX} years."]
        elif chunks:
            kwargs["release_years"] = sorted({int(chunk) for chunk in chunks})
    brands = _checked_text(params, "brands", errors)
    if brands:
        kwargs["brand_slugs"] = [slug.strip() for slug in brands.split(",") if slug.strip()]
    price_field = ProductVariant._meta.get_field("price")
    for bound in ("price_min", "price_max"):
        raw = params.get(bound)
        if raw:
            try:
                kwargs[bound] = parse_decimal_bound(
                    raw, max_digits=price_field.max_digits, decimal_places=price_field.decimal_places
                )
            except DjangoValidationError as exc:
                errors[bound] = exc.messages
    kwargs["in_stock_only"] = bool(_checked_flag(params, "in_stock", errors))
    kwargs["featured_only"] = bool(_checked_flag(params, "featured", errors))
    kwargs["on_sale_only"] = bool(_checked_flag(params, "on_sale", errors))
    _checked_flag(params, "include_facets", errors)  # read by the view; validated with the rest
    kwargs["query"] = _checked_text(params, "q", errors, max_length=PUBLIC_QUERY_MAX_LENGTH).strip()
    ordering = params.get("ordering") or None  # absent: newest, or relevance for a typo-tolerant match
    if ordering is not None and ordering not in PUBLIC_ORDERINGS:
        errors["ordering"] = [f"Must be one of: {', '.join(PUBLIC_ORDERINGS)}."]
    # ?collection= scopes the listing to a live collection's products (the
    # content app provides them; collection_product_ids). Its own order is the
    # default there, and only there.
    collection_slug = _checked_text(params, "collection", errors)
    if collection_slug:
        product_ids = selectors.collection_product_ids(collection_slug.strip().lower())
        if product_ids is None:
            errors["collection"] = ["Unknown collection."]
        else:
            kwargs["product_ids"] = product_ids
            if ordering is None:
                ordering = CURATED_ORDERING
    if ordering == CURATED_ORDERING and not collection_slug:
        errors["ordering"] = ["'curated' needs ?collection=."]
    raw_values = params.get("values", "")
    if raw_values:
        value_ids: list[str] = []
        for chunk in raw_values.split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            try:
                uuid.UUID(chunk)
                value_ids.append(chunk)
            except ValueError:
                errors["values"] = ["Must be a comma-separated list of attribute value ids."]
                break
        if "values" not in errors and len(value_ids) > PUBLIC_VALUES_MAX:
            errors["values"] = [f"At most {PUBLIC_VALUES_MAX} attribute value ids."]
        if "values" not in errors and value_ids:
            kwargs["attribute_filters"] = selectors.group_attribute_value_ids(value_ids)
    ranges = _parse_attribute_ranges(params, category, errors)
    if ranges:
        kwargs["attribute_ranges"] = ranges
    return kwargs, ordering, errors


_ATTR_RANGE_PARAM = re.compile(r"^attr\.([a-z][a-z0-9_]*)_(min|max)$")
_ATTR_RANGE_LIMIT = 10


def _parse_attribute_ranges(
    params: Any, category: Any, errors: dict[str, list[str]]
) -> list[tuple[list[Any], Decimal | None, Decimal | None]]:
    """``?attr.<code>_min=`` / ``?attr.<code>_max=`` on numeric attributes (inclusive bounds)."""
    bounds: dict[str, dict[str, Decimal]] = {}
    number_field = AttributeValue._meta.get_field("value_number")
    for key in params:
        match = _ATTR_RANGE_PARAM.match(key)
        if match is None:
            continue
        code, side = match.groups()
        try:
            value = parse_decimal_bound(
                params[key],
                max_digits=number_field.max_digits,
                decimal_places=number_field.decimal_places,
                allow_negative=True,
            )
        except DjangoValidationError as exc:
            errors[key] = exc.messages
            continue
        bounds.setdefault(code, {})[side] = value
    if len(bounds) > _ATTR_RANGE_LIMIT:
        errors["attr"] = [f"At most {_ATTR_RANGE_LIMIT} attribute ranges."]
        return []
    product_type_id = getattr(category, "product_type_id", None)
    ranges: list[tuple[list[Any], Decimal | None, Decimal | None]] = []
    for code, sides in bounds.items():
        low, high = sides.get("min"), sides.get("max")
        if low is not None and high is not None and low > high:
            errors[f"attr.{code}_min"] = ["Must not be greater than the maximum."]
            continue
        attribute_ids = selectors.get_numeric_filter_attribute_ids(code, product_type_id=product_type_id)
        if not attribute_ids:
            errors[f"attr.{code}"] = ["Unknown numeric attribute."]
            continue
        ranges.append((attribute_ids, low, high))
    return ranges


class ProductListPublicView(PublicCacheMixin, APIView):
    """The storefront listing/search engine (published products only)."""

    authentication_classes: list = []  # public: a sent token is ignored, never refused
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle, ListingSearchThrottle]
    throttle_scope = "storefront_read"

    def get(self, request: Request) -> Response:
        filters, ordering, errors = _parse_public_filters(request)
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        fuzzy = selectors.public_search_is_fuzzy(**filters)  # decided once, for the rows and the facets
        rows = selectors.list_products_public(ordering=ordering, fuzzy=fuzzy, **filters)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        response = paginator.get_paginated_response(ProductCardSerializer(page, many=True).data)
        if _parse_bool(request.query_params.get("include_facets")):
            facets = selectors.get_listing_facets(filters, fuzzy=fuzzy)
            response.data["meta"]["facets"] = ListingFacetsSerializer(facets).data
        return response


class ProductDetailPublicView(PublicCacheMixin, APIView):
    authentication_classes: list = []  # public: a sent token is ignored, never refused
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_read"

    def get(self, request: Request, slug: str) -> Response:
        product = selectors.get_published_product_by_slug(slug)
        if product is None:
            raise NotFound
        return success_response(ProductDetailPublicSerializer(product).data)


class ProductViewBeaconView(APIView):
    """Counts one product-page open. Public and identity-free: nothing about the
    visitor is read or stored, only the product and the Nepal-time day."""

    authentication_classes: list = []  # public: a sent token is ignored, never refused
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_view"

    def post(self, request: Request, slug: str) -> Response:
        product_id = selectors.get_published_product_id_by_slug(slug)
        if product_id is None:
            raise NotFound
        services.record_product_view(product_id=product_id)
        return success_response(message="View recorded.")


class SearchAutocompleteView(PublicCacheMixin, APIView):
    authentication_classes: list = []  # public: a sent token is ignored, never refused
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_search"

    def get(self, request: Request) -> Response:
        errors: dict[str, list[str]] = {}
        query = _checked_text(request.query_params, "q", errors, max_length=PUBLIC_QUERY_MAX_LENGTH).strip()
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        if len(query) < 2:
            return success_response({"products": [], "categories": [], "brands": []})
        found = selectors.search_autocomplete(query)
        found["products"] = AutocompleteProductSerializer(found["products"], many=True).data
        return success_response(found)


class _PublicMediaView(APIView):
    """Raw-bytes media streams (§13). Public, but a staff session may preview what
    the storefront does not show; any other token is ignored."""

    authentication_classes = [OptionalStaffJWTAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    # Their own per-IP bucket: one listing page loads up to 100 images, which
    # would otherwise spend the page-read budget (storefront_read).
    throttle_scope = "storefront_media"


def _stream(handle: Any, *, is_public: bool, content_type: str | None = None) -> FileResponse:
    """A file response; publicly cacheable only when the storefront shows the file."""
    response = FileResponse(handle, content_type=content_type)
    response["Cache-Control"] = PUBLIC_MEDIA_CACHE_CONTROL if is_public else PREVIEW_MEDIA_CACHE_CONTROL
    return response


class ProductImageFileView(_PublicMediaView):
    """Streams one product image. Public by design — product imagery is public
    data; the storage volume itself is never web-served (core settings NOTE)."""

    def get(self, request: Request, pk: str) -> FileResponse | Response:
        raw_width = request.query_params.get("w")
        if raw_width is not None and raw_width not in {str(width) for width in IMAGE_DERIVATIVE_WIDTHS}:
            allowed = ", ".join(str(width) for width in IMAGE_DERIVATIVE_WIDTHS)
            return error_response("VALIDATION_ERROR", "Invalid input.", details={"w": [f"Must be one of: {allowed}."]})
        image = _get_or_404(ProductImage, pk)
        is_public = selectors.is_product_publicly_visible(image.product_id)
        if not is_public and not _is_staff(request):
            # The storefront's own rule (publicly_visible_q): a draft, an archived
            # product, or one under an inactive brand/category/department. Staff
            # may preview; the public cannot tell them from absent.
            raise NotFound
        storage = image.image.storage
        derivative = services.image_derivative_name(image.image.name, int(raw_width)) if raw_width else None
        if derivative and storage.exists(derivative):
            return _stream(storage.open(derivative, "rb"), is_public=is_public, content_type="image/webp")
        # No such width (the original is narrower, or not built yet): the original.
        return _stream(image.image.open("rb"), is_public=is_public)


class _RecordImageFileView(_PublicMediaView):
    """Streams the image field of a brand (logo) or a category (header image):
    public while the record is active; a staff session may preview an inactive one."""

    model: type[Brand] | type[Category]
    file_field: str

    def get(self, request: Request, pk: str) -> FileResponse:
        record = _get_or_404(self.model, pk)
        stored = getattr(record, self.file_field)
        if not stored or (not record.is_active and not _is_staff(request)):
            raise NotFound
        return _stream(stored.open("rb"), is_public=record.is_active)


class CategoryImageFileView(_RecordImageFileView):
    """Streams one category's header image."""

    model, file_field = Category, "image"


class BrandLogoFileView(_RecordImageFileView):
    """Streams one brand's logo."""

    model, file_field = Brand, "logo"
