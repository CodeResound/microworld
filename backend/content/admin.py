"""Django admin for the content app: read-only inspection (§13). Writes go
through the API, which validates (HTML, images, colours, the item cap) and
writes the audit trail."""

from django.contrib import admin

from content.models import BlogPost, Collection, CollectionItem, FaqItem, HeroSlide, Page


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ["title", "slug", "is_published", "last_updated_at"]
    list_filter = ["is_published"]
    search_fields = ["title", "slug"]
    readonly_fields = [field.name for field in Page._meta.fields]

    def has_add_permission(self, request) -> bool:  # noqa: ANN001
        return False

    def has_change_permission(self, request, obj=None) -> bool:  # noqa: ANN001
        return False

    def has_delete_permission(self, request, obj=None) -> bool:  # noqa: ANN001
        return False


class _ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request) -> bool:  # noqa: ANN001
        return False

    def has_change_permission(self, request, obj=None) -> bool:  # noqa: ANN001
        return False

    def has_delete_permission(self, request, obj=None) -> bool:  # noqa: ANN001
        return False


@admin.register(Collection)
class CollectionAdmin(_ReadOnlyAdmin):
    list_display = ["card_title", "slug", "is_published", "shows_from", "shows_until", "position"]
    list_filter = ["is_published"]
    search_fields = ["card_title", "label", "slug"]
    readonly_fields = [field.name for field in Collection._meta.fields]


@admin.register(CollectionItem)
class CollectionItemAdmin(_ReadOnlyAdmin):
    list_display = ["collection", "product", "position"]
    list_select_related = ["collection", "product"]
    search_fields = ["collection__slug", "product__name"]
    readonly_fields = [field.name for field in CollectionItem._meta.fields]


@admin.register(FaqItem)
class FaqItemAdmin(_ReadOnlyAdmin):
    list_display = ["question", "topic", "is_published", "position"]
    list_filter = ["is_published"]
    search_fields = ["question", "topic"]
    readonly_fields = [field.name for field in FaqItem._meta.fields]


@admin.register(BlogPost)
class BlogPostAdmin(_ReadOnlyAdmin):
    list_display = ["title", "slug", "is_published", "published_at"]
    list_filter = ["is_published"]
    search_fields = ["title", "slug"]
    readonly_fields = [field.name for field in BlogPost._meta.fields]


@admin.register(HeroSlide)
class HeroSlideAdmin(_ReadOnlyAdmin):
    list_display = ["product", "quote", "is_published", "shows_from", "shows_until", "position"]
    list_select_related = ["product"]
    list_filter = ["is_published"]
    search_fields = ["quote", "product__name"]
    readonly_fields = [field.name for field in HeroSlide._meta.fields]
