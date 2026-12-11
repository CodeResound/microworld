"""Core Policy Engine endpoint declarations for the content app (§35)."""

from typing import Any

_CATEGORY = {"category_key": "content", "category_display_name": "Content"}
_STOREFRONT = {"category_key": "storefront", "category_display_name": "Public Storefront"}

_REASON = (
    "First registration of the content app (ROADMAP.md §20, Phase 3; storefront request CON-2): policy "
    "pages per concepts/content.txt, approved by the owner on 2026-12-08. New endpoints, no prior "
    "consumers, no compatibility impact (§22)."
)


def _entry(
    *,
    model_key: str,
    model_display_name: str,
    endpoint_key: str,
    action: str,
    operation_type: str,
    display_name: str,
    description: str,
    http_method: str,
    route_pattern: str,
    view: str,
    risk_level: str,
    category: dict[str, str],
    requires: str | None = None,
    change_reason: str = _REASON,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "app_key": "content",
        "app_display_name": "Content",
        "model_key": model_key,
        "model_display_name": model_display_name,
        "endpoint_key": endpoint_key,
        "permission_key": f"content.{model_key}.{action}",
        "operation_type": operation_type,
        "display_name": display_name,
        "description": description,
        "http_method": http_method,
        "route_pattern": route_pattern,
        "view_import_path": f"content.views.{view}",
        "risk_level": risk_level,
        "version": "1.0.0",
        "is_internal": False,
        "change_summary": f"Initial registration: {display_name}.",
        "change_reason": change_reason,
        **category,
    }
    if requires:
        entry["dependencies"] = [
            {
                "target_permission_key": requires,
                "direction": "forward",
                "dependency_type": "requires",
                "enforcement_mode": "strict",
                "reason": f"Meaningful only for a caller who can already use {requires}.",
            }
        ]
    else:
        entry["is_dependency_root"] = True
        entry["dependencies"] = []
    return entry


_PAGES = "/api/v1/content/admin/pages/"
_PAGE = "/api/v1/content/admin/pages/<pk>/"
_PAGE_FIELDS = {"model_key": "page", "model_display_name": "Page", "category": _CATEGORY}
_PUBLIC = {"model_key": "storefront", "model_display_name": "Storefront", "category": _STOREFRONT}

POLICY_ENDPOINTS: list[dict[str, Any]] = [
    _entry(
        **_PAGE_FIELDS,
        endpoint_key="admin-page-list",
        action="list",
        operation_type="list",
        display_name="List Pages",
        description="Every page, published or not, by title, without its body; ?q= matches title or slug (staff).",
        http_method="GET",
        route_pattern=_PAGES,
        view="PageAdminView",
        risk_level="low",
    ),
    _entry(
        **_PAGE_FIELDS,
        endpoint_key="admin-page-create",
        action="create",
        operation_type="create",
        display_name="Create Page",
        description=(
            "Create a policy page: slug, title, Markdown body (HTML tags and unsafe link schemes refused), "
            "SEO title and description, published flag. Published, it is public at once (staff)."
        ),
        http_method="POST",
        route_pattern=_PAGES,
        view="PageAdminView",
        risk_level="medium",
        requires="content.page.list",
    ),
    _entry(
        **_PAGE_FIELDS,
        endpoint_key="admin-page-read",
        action="read",
        operation_type="read",
        display_name="Read Page",
        description="One page with its body, published or not: the editor and its preview (staff).",
        http_method="GET",
        route_pattern=_PAGE,
        view="PageAdminDetailView",
        risk_level="low",
        requires="content.page.list",
    ),
    _entry(
        **_PAGE_FIELDS,
        endpoint_key="admin-page-update",
        action="update",
        operation_type="update",
        display_name="Update Page",
        description=(
            "Partial update, including publishing and unpublishing. A title or body change moves the "
            "page's public last-updated date (staff)."
        ),
        http_method="PATCH",
        route_pattern=_PAGE,
        view="PageAdminDetailView",
        risk_level="medium",
        requires="content.page.read",
    ),
    _entry(
        **_PAGE_FIELDS,
        endpoint_key="admin-page-delete",
        action="delete",
        operation_type="delete",
        display_name="Delete Page",
        description="Delete a page; a published one disappears from the storefront at once (staff).",
        http_method="DELETE",
        route_pattern=_PAGE,
        view="PageAdminDetailView",
        risk_level="medium",
        requires="content.page.read",
    ),
    _entry(
        **_PUBLIC,
        endpoint_key="public-page-list",
        action="pages",
        operation_type="list",
        display_name="Published Pages",
        description="PUBLIC. The published pages' slugs and titles, by title, unpaginated: the storefront footer.",
        http_method="GET",
        route_pattern="/api/v1/content/public/pages/",
        view="PageListPublicView",
        risk_level="low",
    ),
    _entry(
        **_PUBLIC,
        endpoint_key="public-page-read",
        action="page",
        operation_type="read",
        display_name="Published Page",
        description=(
            "PUBLIC. One published page by slug: title, Markdown body, SEO fields and last-updated date (with "
            "BS). 404 unless published."
        ),
        http_method="GET",
        route_pattern="/api/v1/content/public/pages/<slug>/",
        view="PagePublicView",
        risk_level="low",
    ),
]


_COLLECTION_REASON = (
    "Content Phase 4 (ROADMAP.md §20; storefront request CON-1): hand-picked, ordered collections per "
    "concepts/content.txt, approved by the owner on 2026-12-08. New endpoints, no prior consumers, no "
    "compatibility impact (§22)."
)
_COLLECTIONS = "/api/v1/content/admin/collections/"
_COLLECTION = "/api/v1/content/admin/collections/<pk>/"
_ITEMS = "/api/v1/content/admin/collections/<pk>/items/"
_COLLECTION_FIELDS = {
    "model_key": "collection",
    "model_display_name": "Collection",
    "category": _CATEGORY,
    "change_reason": _COLLECTION_REASON,
}
_PUBLIC_COLLECTION = {**_PUBLIC, "change_reason": _COLLECTION_REASON}

POLICY_ENDPOINTS += [
    _entry(
        **_COLLECTION_FIELDS,
        endpoint_key="admin-collection-list",
        action="list",
        operation_type="list",
        display_name="List Collections",
        description=(
            "Every collection, live or not, by position then card title, with item counts and is_live; ?q= "
            "matches card title, label or slug (staff)."
        ),
        http_method="GET",
        route_pattern=_COLLECTIONS,
        view="CollectionAdminView",
        risk_level="low",
    ),
    _entry(
        **_COLLECTION_FIELDS,
        endpoint_key="admin-collection-create",
        action="create",
        operation_type="create",
        display_name="Create Collection",
        description=(
            "Create a collection: slug, label, card and page titles, tagline, description, header and card images "
            "(multipart, JPEG/PNG/WEBP up to 5 MB), text and action colours (#RRGGBB), published flag, optional "
            "window (Nepal time), position (staff)."
        ),
        http_method="POST",
        route_pattern=_COLLECTIONS,
        view="CollectionAdminView",
        risk_level="medium",
        requires="content.collection.list",
    ),
    _entry(
        **_COLLECTION_FIELDS,
        endpoint_key="admin-collection-read",
        action="read",
        operation_type="read",
        display_name="Read Collection",
        description="One collection, live or not, with its item counts (staff).",
        http_method="GET",
        route_pattern=_COLLECTION,
        view="CollectionAdminDetailView",
        risk_level="low",
        requires="content.collection.list",
    ),
    _entry(
        **_COLLECTION_FIELDS,
        endpoint_key="admin-collection-update",
        action="update",
        operation_type="update",
        display_name="Update Collection",
        description=(
            "Partial update, including publishing, the window and the images (null clears one; a replaced or "
            "cleared file is purged) (staff)."
        ),
        http_method="PATCH",
        route_pattern=_COLLECTION,
        view="CollectionAdminDetailView",
        risk_level="medium",
        requires="content.collection.read",
    ),
    _entry(
        **_COLLECTION_FIELDS,
        endpoint_key="admin-collection-delete",
        action="delete",
        operation_type="delete",
        display_name="Delete Collection",
        description="Delete a collection with its items and image files; the products are untouched (staff).",
        http_method="DELETE",
        route_pattern=_COLLECTION,
        view="CollectionAdminDetailView",
        risk_level="medium",
        requires="content.collection.read",
    ),
    _entry(
        **_COLLECTION_FIELDS,
        endpoint_key="admin-collection-item-list",
        action="list_items",
        operation_type="list",
        display_name="List Collection Items",
        description="A collection's products in order, any status, each with is_visible (staff).",
        http_method="GET",
        route_pattern=_ITEMS,
        view="CollectionItemsAdminView",
        risk_level="low",
        requires="content.collection.read",
    ),
    _entry(
        **_COLLECTION_FIELDS,
        endpoint_key="admin-collection-item-add",
        action="add_item",
        operation_type="custom",
        display_name="Add Collection Item",
        description="Append a product (any status) to the end of a collection; at most 200 (staff).",
        http_method="POST",
        route_pattern=_ITEMS,
        view="CollectionItemsAdminView",
        risk_level="medium",
        requires="content.collection.list_items",
    ),
    _entry(
        **_COLLECTION_FIELDS,
        endpoint_key="admin-collection-item-order",
        action="order_items",
        operation_type="custom",
        display_name="Reorder Collection Items",
        description="Set the order of a collection's items: every item id exactly once (staff).",
        http_method="PUT",
        route_pattern="/api/v1/content/admin/collections/<pk>/items/order/",
        view="CollectionItemsOrderAdminView",
        risk_level="medium",
        requires="content.collection.list_items",
    ),
    _entry(
        **_COLLECTION_FIELDS,
        endpoint_key="admin-collection-item-remove",
        action="remove_item",
        operation_type="custom",
        display_name="Remove Collection Item",
        description="Take a product out of a collection; the product itself is untouched (staff).",
        http_method="DELETE",
        route_pattern="/api/v1/content/admin/collections/<pk>/items/<item_id>/",
        view="CollectionItemAdminDetailView",
        risk_level="medium",
        requires="content.collection.list_items",
    ),
    _entry(
        **_PUBLIC_COLLECTION,
        endpoint_key="public-collection-list",
        action="collections",
        operation_type="list",
        display_name="Live Collections",
        description=(
            "PUBLIC. The live collections with at least one product the storefront shows, by position, "
            "unpaginated: the home featured cards."
        ),
        http_method="GET",
        route_pattern="/api/v1/content/public/collections/",
        view="CollectionListPublicView",
        risk_level="low",
    ),
    _entry(
        **_PUBLIC_COLLECTION,
        endpoint_key="public-collection-read",
        action="collection",
        operation_type="read",
        display_name="Live Collection",
        description=(
            "PUBLIC. A live collection's page header by slug. Its products come from the inventory listing with "
            "?collection=<slug>. 404 unless live."
        ),
        http_method="GET",
        route_pattern="/api/v1/content/public/collections/<slug>/",
        view="CollectionPublicView",
        risk_level="low",
    ),
    _entry(
        **_PUBLIC_COLLECTION,
        endpoint_key="collection-image-file",
        action="collection_image",
        operation_type="read",
        display_name="Collection Image",
        description=(
            "PUBLIC. Streams a collection's header or card image (kind header|card) while the collection is live; "
            "a staff session may preview otherwise."
        ),
        http_method="GET",
        route_pattern="/api/v1/content/collections/<pk>/images/<kind>/",
        view="CollectionImageFileView",
        risk_level="low",
    ),
]


_FAQ_BLOG_REASON = (
    "Content FAQ and blog (ROADMAP.md §21 Phase 5): built on the owner's decision of 2026-12-08, shapes per "
    "concepts/content.txt revision 2026-12-09. New endpoints, no prior consumers, no compatibility impact (§22)."
)
_FAQS = "/api/v1/content/admin/faq/"
_FAQ = "/api/v1/content/admin/faq/<pk>/"
_FAQ_FIELDS = {
    "model_key": "faq_item",
    "model_display_name": "FAQ Item",
    "category": _CATEGORY,
    "change_reason": _FAQ_BLOG_REASON,
}
_POSTS = "/api/v1/content/admin/blog/"
_POST = "/api/v1/content/admin/blog/<pk>/"
_POST_FIELDS = {
    "model_key": "blog_post",
    "model_display_name": "Blog Post",
    "category": _CATEGORY,
    "change_reason": _FAQ_BLOG_REASON,
}
_PUBLIC_FAQ_BLOG = {**_PUBLIC, "change_reason": _FAQ_BLOG_REASON}

POLICY_ENDPOINTS += [
    _entry(
        **_FAQ_FIELDS,
        endpoint_key="admin-faq-list",
        action="list",
        operation_type="list",
        display_name="List FAQ Items",
        description="Every FAQ item, published or not, in display order; ?q= matches question or topic (staff).",
        http_method="GET",
        route_pattern=_FAQS,
        view="FaqAdminView",
        risk_level="low",
    ),
    _entry(
        **_FAQ_FIELDS,
        endpoint_key="admin-faq-create",
        action="create",
        operation_type="create",
        display_name="Create FAQ Item",
        description=(
            "Add a question with a Markdown answer (HTML tags and unsafe link schemes refused), an optional "
            "topic, a position (last when omitted) and a published flag. At most 200 items (staff)."
        ),
        http_method="POST",
        route_pattern=_FAQS,
        view="FaqAdminView",
        risk_level="medium",
        requires="content.faq_item.list",
    ),
    _entry(
        **_FAQ_FIELDS,
        endpoint_key="admin-faq-read",
        action="read",
        operation_type="read",
        display_name="Read FAQ Item",
        description="One FAQ item, published or not (staff).",
        http_method="GET",
        route_pattern=_FAQ,
        view="FaqAdminDetailView",
        risk_level="low",
        requires="content.faq_item.list",
    ),
    _entry(
        **_FAQ_FIELDS,
        endpoint_key="admin-faq-update",
        action="update",
        operation_type="update",
        display_name="Update FAQ Item",
        description="Partial update, including position, publishing and unpublishing (staff).",
        http_method="PATCH",
        route_pattern=_FAQ,
        view="FaqAdminDetailView",
        risk_level="medium",
        requires="content.faq_item.read",
    ),
    _entry(
        **_FAQ_FIELDS,
        endpoint_key="admin-faq-delete",
        action="delete",
        operation_type="delete",
        display_name="Delete FAQ Item",
        description="Delete an FAQ item; a published one leaves the storefront FAQ at once (staff).",
        http_method="DELETE",
        route_pattern=_FAQ,
        view="FaqAdminDetailView",
        risk_level="medium",
        requires="content.faq_item.read",
    ),
    _entry(
        **_PUBLIC_FAQ_BLOG,
        endpoint_key="public-faq",
        action="faq",
        operation_type="list",
        display_name="Storefront FAQ",
        description="PUBLIC. Every published FAQ item in display order, unpaginated (at most 200).",
        http_method="GET",
        route_pattern="/api/v1/content/public/faq/",
        view="FaqPublicView",
        risk_level="low",
    ),
    _entry(
        **_POST_FIELDS,
        endpoint_key="admin-blog-list",
        action="list",
        operation_type="list",
        display_name="List Blog Posts",
        description=(
            "Every post, published or not, without its body: drafts never published first, then newest "
            "published; ?q= matches title or slug (staff)."
        ),
        http_method="GET",
        route_pattern=_POSTS,
        view="BlogAdminView",
        risk_level="low",
    ),
    _entry(
        **_POST_FIELDS,
        endpoint_key="admin-blog-create",
        action="create",
        operation_type="create",
        display_name="Create Blog Post",
        description=(
            "Create a post: slug, title, excerpt, Markdown body (HTML tags and unsafe link schemes refused), "
            "optional cover image (multipart), byline, SEO fields, published flag. Publishing sets "
            "published_at once (staff)."
        ),
        http_method="POST",
        route_pattern=_POSTS,
        view="BlogAdminView",
        risk_level="medium",
        requires="content.blog_post.list",
    ),
    _entry(
        **_POST_FIELDS,
        endpoint_key="admin-blog-read",
        action="read",
        operation_type="read",
        display_name="Read Blog Post",
        description="One post with its body, published or not: the editor and its preview (staff).",
        http_method="GET",
        route_pattern=_POST,
        view="BlogAdminDetailView",
        risk_level="low",
        requires="content.blog_post.list",
    ),
    _entry(
        **_POST_FIELDS,
        endpoint_key="admin-blog-update",
        action="update",
        operation_type="update",
        display_name="Update Blog Post",
        description=(
            "Partial update, including publishing, unpublishing and the cover (null clears it). The first "
            "publish sets published_at; it never moves after (staff)."
        ),
        http_method="PATCH",
        route_pattern=_POST,
        view="BlogAdminDetailView",
        risk_level="medium",
        requires="content.blog_post.read",
    ),
    _entry(
        **_POST_FIELDS,
        endpoint_key="admin-blog-delete",
        action="delete",
        operation_type="delete",
        display_name="Delete Blog Post",
        description="Delete a post and its cover; a published one leaves the storefront at once (staff).",
        http_method="DELETE",
        route_pattern=_POST,
        view="BlogAdminDetailView",
        risk_level="medium",
        requires="content.blog_post.read",
    ),
    _entry(
        **_PUBLIC_FAQ_BLOG,
        endpoint_key="public-blog-list",
        action="blog_posts",
        operation_type="list",
        display_name="Published Blog Posts",
        description="PUBLIC. Published posts, newest first, paginated, without bodies: the blog index.",
        http_method="GET",
        route_pattern="/api/v1/content/public/blog/",
        view="BlogListPublicView",
        risk_level="low",
    ),
    _entry(
        **_PUBLIC_FAQ_BLOG,
        endpoint_key="public-blog-read",
        action="blog_post",
        operation_type="read",
        display_name="Published Blog Post",
        description="PUBLIC. One published post by slug, with its Markdown body and SEO fields. 404 unless published.",
        http_method="GET",
        route_pattern="/api/v1/content/public/blog/<slug>/",
        view="BlogPostPublicView",
        risk_level="low",
    ),
    _entry(
        **_PUBLIC_FAQ_BLOG,
        endpoint_key="blog-cover-file",
        action="blog_cover",
        operation_type="read",
        display_name="Blog Cover Image",
        description=(
            "PUBLIC. Streams a post's cover image while the post is published; a staff session may preview otherwise."
        ),
        http_method="GET",
        route_pattern="/api/v1/content/blog/<pk>/cover/",
        view="BlogCoverFileView",
        risk_level="low",
    ),
]


_HERO_REASON = (
    "Content home hero (ROADMAP.md §21 Phase 6; part of storefront request CON-3): rotating slides on the "
    "owner's decision of 2026-12-08, shapes per concepts/content.txt revision 2026-12-09. New endpoints, no "
    "prior consumers, no compatibility impact (§22)."
)
_SLIDES = "/api/v1/content/admin/hero/"
_SLIDE = "/api/v1/content/admin/hero/<pk>/"
_HERO_FIELDS = {
    "model_key": "hero_slide",
    "model_display_name": "Hero Slide",
    "category": _CATEGORY,
    "change_reason": _HERO_REASON,
}

POLICY_ENDPOINTS += [
    _entry(
        **_HERO_FIELDS,
        endpoint_key="admin-hero-list",
        action="list",
        operation_type="list",
        display_name="List Hero Slides",
        description="Every home hero slide, live or not, in display order, with its product and is_visible (staff).",
        http_method="GET",
        route_pattern=_SLIDES,
        view="HeroSlideAdminView",
        risk_level="low",
    ),
    _entry(
        **_HERO_FIELDS,
        endpoint_key="admin-hero-create",
        action="create",
        operation_type="create",
        display_name="Create Hero Slide",
        description=(
            "Add a slide: a product, a YouTube video URL, a quote, an optional display-only price (never "
            "charged), an optional Nepal-time window, a position. At most 20 slides (staff)."
        ),
        http_method="POST",
        route_pattern=_SLIDES,
        view="HeroSlideAdminView",
        risk_level="medium",
        requires="content.hero_slide.list",
    ),
    _entry(
        **_HERO_FIELDS,
        endpoint_key="admin-hero-read",
        action="read",
        operation_type="read",
        display_name="Read Hero Slide",
        description="One slide, live or not, with is_live and is_visible (staff).",
        http_method="GET",
        route_pattern=_SLIDE,
        view="HeroSlideAdminDetailView",
        risk_level="low",
        requires="content.hero_slide.list",
    ),
    _entry(
        **_HERO_FIELDS,
        endpoint_key="admin-hero-update",
        action="update",
        operation_type="update",
        display_name="Update Hero Slide",
        description="Partial update, including the product, publishing, the window and the position (staff).",
        http_method="PATCH",
        route_pattern=_SLIDE,
        view="HeroSlideAdminDetailView",
        risk_level="medium",
        requires="content.hero_slide.read",
    ),
    _entry(
        **_HERO_FIELDS,
        endpoint_key="admin-hero-delete",
        action="delete",
        operation_type="delete",
        display_name="Delete Hero Slide",
        description="Delete a slide; a live one leaves the storefront hero at once (staff).",
        http_method="DELETE",
        route_pattern=_SLIDE,
        view="HeroSlideAdminDetailView",
        risk_level="medium",
        requires="content.hero_slide.read",
    ),
    _entry(
        **_PUBLIC,
        change_reason=_HERO_REASON,
        endpoint_key="public-hero",
        action="hero",
        operation_type="list",
        display_name="Home Hero",
        description=(
            "PUBLIC. The live home hero slides whose product the storefront shows, in display order, "
            "unpaginated, each with the product's ProductCard."
        ),
        http_method="GET",
        route_pattern="/api/v1/content/public/hero/",
        view="HeroPublicView",
        risk_level="low",
    ),
]


_HOME_SECTION_REASON = (
    "Content home Browse sections (owner request 2026-12-11): staff pin categories to the storefront home; "
    "each published section shows the category's top 16 products (featured, then popular, then newest; "
    "subcategories included), read in one public call. New endpoints, no prior consumers, no "
    "compatibility impact (§22)."
)
_HOME_SECTIONS = "/api/v1/content/admin/home-sections/"
_HOME_SECTION = "/api/v1/content/admin/home-sections/<pk>/"
_HOME_SECTION_FIELDS = {
    "model_key": "home_section",
    "model_display_name": "Home Browse Section",
    "category": _CATEGORY,
    "change_reason": _HOME_SECTION_REASON,
}

POLICY_ENDPOINTS += [
    _entry(
        **_HOME_SECTION_FIELDS,
        endpoint_key="admin-home-section-list",
        action="list",
        operation_type="list",
        display_name="List Home Browse Sections",
        description="Every pinned category section, published or not, in display order, with is_visible (staff).",
        http_method="GET",
        route_pattern=_HOME_SECTIONS,
        view="HomeSectionAdminView",
        risk_level="low",
    ),
    _entry(
        **_HOME_SECTION_FIELDS,
        endpoint_key="admin-home-section-create",
        action="create",
        operation_type="create",
        display_name="Pin Category to Home",
        description=(
            "Pin a category to the home Browse section: the category, an optional heading, a position, "
            "publishing. One section per category; at most 12 sections (staff)."
        ),
        http_method="POST",
        route_pattern=_HOME_SECTIONS,
        view="HomeSectionAdminView",
        risk_level="medium",
        requires="content.home_section.list",
    ),
    _entry(
        **_HOME_SECTION_FIELDS,
        endpoint_key="admin-home-section-read",
        action="read",
        operation_type="read",
        display_name="Read Home Browse Section",
        description="One section, published or not, with its category and is_visible (staff).",
        http_method="GET",
        route_pattern=_HOME_SECTION,
        view="HomeSectionAdminDetailView",
        risk_level="low",
        requires="content.home_section.list",
    ),
    _entry(
        **_HOME_SECTION_FIELDS,
        endpoint_key="admin-home-section-update",
        action="update",
        operation_type="update",
        display_name="Update Home Browse Section",
        description="Partial update: the category, the heading, the position, publishing (staff).",
        http_method="PATCH",
        route_pattern=_HOME_SECTION,
        view="HomeSectionAdminDetailView",
        risk_level="medium",
        requires="content.home_section.read",
    ),
    _entry(
        **_HOME_SECTION_FIELDS,
        endpoint_key="admin-home-section-delete",
        action="delete",
        operation_type="delete",
        display_name="Unpin Home Browse Section",
        description="Delete a section; the category leaves the home Browse section at once (staff).",
        http_method="DELETE",
        route_pattern=_HOME_SECTION,
        view="HomeSectionAdminDetailView",
        risk_level="medium",
        requires="content.home_section.read",
    ),
    _entry(
        **_PUBLIC,
        change_reason=_HOME_SECTION_REASON,
        endpoint_key="public-home-sections",
        action="home_sections",
        operation_type="list",
        display_name="Home Browse Sections",
        description=(
            "PUBLIC. The published Browse sections on categories the storefront shows, in display order, "
            "unpaginated, each with its heading, category header and up to 16 ProductCards (featured, then "
            "popular, then newest; subcategories included). Sections with no listed product are left out."
        ),
        http_method="GET",
        route_pattern="/api/v1/content/public/home-sections/",
        view="HomeSectionsPublicView",
        risk_level="low",
    ),
]
