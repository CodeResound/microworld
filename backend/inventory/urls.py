"""URL routes for the inventory app (mounted at /api/v1/inventory/)."""

from django.urls import path

from inventory import views

app_name = "inventory"

urlpatterns = [
    # Admin — taxonomy
    path("departments/", views.DepartmentAdminView.as_view(), name="department-list"),
    path("departments/<uuid:pk>/", views.DepartmentAdminDetailView.as_view(), name="department-detail"),
    path("categories/", views.CategoryAdminView.as_view(), name="category-list"),
    path("categories/<uuid:pk>/", views.CategoryAdminDetailView.as_view(), name="category-detail"),
    path("brands/", views.BrandAdminView.as_view(), name="brand-list"),
    path("brands/<uuid:pk>/", views.BrandAdminDetailView.as_view(), name="brand-detail"),
    path("product-types/", views.ProductTypeAdminView.as_view(), name="product-type-list"),
    path("product-types/<uuid:pk>/", views.ProductTypeAdminDetailView.as_view(), name="product-type-detail"),
    path("attributes/", views.AttributeAdminView.as_view(), name="attribute-list"),
    path("attributes/<uuid:pk>/", views.AttributeAdminDetailView.as_view(), name="attribute-detail"),
    path("attribute-values/", views.AttributeValueAdminView.as_view(), name="attribute-value-list"),
    path(
        "attribute-values/<uuid:pk>/",
        views.AttributeValueAdminDetailView.as_view(),
        name="attribute-value-detail",
    ),
    # Admin — products
    path("products/", views.ProductAdminView.as_view(), name="product-list"),
    path("products/<uuid:pk>/", views.ProductAdminDetailView.as_view(), name="product-detail"),
    path("products/<uuid:pk>/publish/", views.ProductPublishView.as_view(), name="product-publish"),
    path("products/<uuid:pk>/archive/", views.ProductArchiveView.as_view(), name="product-archive"),
    path(
        "products/<uuid:pk>/specifications/",
        views.ProductSpecificationSetView.as_view(),
        name="product-specifications",
    ),
    path("products/<uuid:pk>/attributes/", views.ProductAttributeSetView.as_view(), name="product-attributes"),
    path("products/<uuid:pk>/variants/", views.VariantCreateView.as_view(), name="variant-create"),
    path("products/<uuid:pk>/images/", views.ProductImageView.as_view(), name="image-create"),
    path("products/<uuid:pk>/related/", views.RelatedProductView.as_view(), name="related-create"),
    path("related/<uuid:pk>/", views.RelatedProductDetailView.as_view(), name="related-detail"),
    # Admin — variants / stock / images
    path("variants/", views.VariantListView.as_view(), name="variant-list"),
    path("variants/low-stock/", views.LowStockView.as_view(), name="variant-low-stock"),
    path("variants/<uuid:pk>/", views.VariantDetailView.as_view(), name="variant-detail"),
    path(
        "variants/<uuid:pk>/stock-movements/",
        views.StockMovementView.as_view(),
        name="variant-stock-movements",
    ),
    path("images/<uuid:pk>/", views.ProductImageDetailView.as_view(), name="image-detail"),
    # Public storefront
    path("public/navigation/", views.StorefrontNavView.as_view(), name="public-navigation"),
    path("public/brands/", views.BrandListPublicView.as_view(), name="public-brand-list"),
    path("public/brands/<slug:slug>/", views.BrandDetailPublicView.as_view(), name="public-brand-detail"),
    path("public/products/", views.ProductListPublicView.as_view(), name="public-product-list"),
    path("public/products/<slug:slug>/", views.ProductDetailPublicView.as_view(), name="public-product-detail"),
    path("public/products/<slug:slug>/view/", views.ProductViewBeaconView.as_view(), name="public-product-view"),
    path("public/search/autocomplete/", views.SearchAutocompleteView.as_view(), name="public-autocomplete"),
    # Public media streaming (product imagery is public data; the volume is not web-served)
    path("images/<uuid:pk>/file/", views.ProductImageFileView.as_view(), name="image-file"),
    path("brands/<uuid:pk>/logo/", views.BrandLogoFileView.as_view(), name="brand-logo"),
    path("categories/<uuid:pk>/image/", views.CategoryImageFileView.as_view(), name="category-image"),
]
