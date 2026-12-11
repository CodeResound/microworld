from django.urls import path

from content import views

app_name = "content"

urlpatterns = [
    path("admin/pages/", views.PageAdminView.as_view(), name="admin-pages"),
    path("admin/pages/<str:pk>/", views.PageAdminDetailView.as_view(), name="admin-page-detail"),
    path("public/pages/", views.PageListPublicView.as_view(), name="public-pages"),
    path("public/pages/<str:slug>/", views.PagePublicView.as_view(), name="public-page-detail"),
    path("admin/collections/", views.CollectionAdminView.as_view(), name="admin-collections"),
    path("admin/collections/<str:pk>/", views.CollectionAdminDetailView.as_view(), name="admin-collection-detail"),
    path(
        "admin/collections/<str:pk>/items/",
        views.CollectionItemsAdminView.as_view(),
        name="admin-collection-items",
    ),
    path(
        "admin/collections/<str:pk>/items/order/",
        views.CollectionItemsOrderAdminView.as_view(),
        name="admin-collection-items-order",
    ),
    path(
        "admin/collections/<str:pk>/items/<str:item_id>/",
        views.CollectionItemAdminDetailView.as_view(),
        name="admin-collection-item-detail",
    ),
    path("public/collections/", views.CollectionListPublicView.as_view(), name="public-collections"),
    path("public/collections/<str:slug>/", views.CollectionPublicView.as_view(), name="public-collection-detail"),
    path(
        "collections/<str:pk>/images/<str:kind>/",
        views.CollectionImageFileView.as_view(),
        name="collection-image",
    ),
    path("admin/faq/", views.FaqAdminView.as_view(), name="admin-faq"),
    path("admin/faq/<str:pk>/", views.FaqAdminDetailView.as_view(), name="admin-faq-detail"),
    path("public/faq/", views.FaqPublicView.as_view(), name="public-faq"),
    path("admin/blog/", views.BlogAdminView.as_view(), name="admin-blog"),
    path("admin/blog/<str:pk>/", views.BlogAdminDetailView.as_view(), name="admin-blog-detail"),
    path("public/blog/", views.BlogListPublicView.as_view(), name="public-blog"),
    path("public/blog/<str:slug>/", views.BlogPostPublicView.as_view(), name="public-blog-detail"),
    path("blog/<str:pk>/cover/", views.BlogCoverFileView.as_view(), name="blog-cover"),
    path("admin/hero/", views.HeroSlideAdminView.as_view(), name="admin-hero"),
    path("admin/hero/<str:pk>/", views.HeroSlideAdminDetailView.as_view(), name="admin-hero-detail"),
    path("public/hero/", views.HeroPublicView.as_view(), name="public-hero"),
    path("admin/home-sections/", views.HomeSectionAdminView.as_view(), name="admin-home-sections"),
    path(
        "admin/home-sections/<str:pk>/", views.HomeSectionAdminDetailView.as_view(), name="admin-home-section-detail"
    ),
    path("public/home-sections/", views.HomeSectionsPublicView.as_view(), name="public-home-sections"),
]
