# Debug History — Inventory

## 2026-12-08 — Public facets ran one aggregate per filterable attribute

**Endpoint/module:** `GET /api/v1/inventory/public/products/?include_facets=true` (`inventory.selectors.get_listing_facets`)
**Problem:** ROADMAP.md §3.6. The attribute facets ran one aggregate per filterable attribute, each re-executing the filtered listing as a subquery. On a type with 12 filterable attributes that was 12 listing executions on top of brands, price and years, on an anonymous endpoint (120 requests a minute per IP).
**Root cause:** Disjunctive counting needs a product set per attribute only for the attributes the request filters on, but every attribute got its own query.
**Changed files:** `inventory/selectors.py`, `inventory/tests/test_listing_filters.py`
**Fix summary:** `_facet_value_rows` counts the values of many attributes in one grouped query. Attributes the request does not filter on share the full filter set and are counted together; each attribute it filters on still gets its own query, without its own values. The payload is unchanged.
**Contract impact:** None.
**Tests added/updated:** `test_listing_filters.py::DisjunctiveFacetTests::test_facet_queries_do_not_grow_with_filterable_attributes` — six more filterable attributes add no query; it failed before the fix.
**Notes for future AI:** This also unblocks INV-6 (attribute facets on mixed listings), which was deferred until this was fixed.

---

## 2026-09-27 — Integrity audit: category moves, variant and image deletes, write races, attribute edits

**Endpoint/module:** `PATCH categories/<pk>/` (`services.validate_category_tree`, `update_category`); `PATCH`/`DELETE variants/<pk>/` (`services.update_variant`, `delete_variant`); `POST products/<pk>/variants/` (`create_variant`); `POST products/<pk>/images/`, `PATCH`/`DELETE images/<pk>/` (`add_image`, `update_image`, `delete_image`); `DELETE products/<pk>/` (`delete_draft_product`); `PATCH attributes/<pk>/` (`update_taxonomy_record`); `PATCH attribute-values/<pk>/` (`update_attribute_value`); `PATCH products/<pk>/` (`update_product`)
**Problem:**
1. The tree check measured only the moved category's own new depth. Moving a category that had children under a second-level one put them at depth 4 and 5, below what `get_category_descendant_ids` and the admin counts walk (two child hops), so those products fell out of `?category=` listings and counts. Changing a root category's department returned early (no parent to compare), and its children kept the old department.
2. `delete_variant` deleted the variant's images by CASCADE: their files and WebP copies stayed on disk, a deleted primary was not replaced, and a published product could lose every image, the rule `delete_image` enforces. Deleting or deactivating a published product's last active variant, or its default, was not guarded; a deactivated default left the storefront with no preselected variant.
3. `delete_image` and `delete_draft_product` removed files before the transaction committed, so a rolled-back delete pointed at files that were gone; a draft that another app PROTECT-references raised `ProtectedError` (500) after its files were already deleted.
4. Two concurrent first variants (or images) of one product were both made the default (primary): the partial unique index answered with a 500. Two concurrent deletes of a published product's last two images both passed the last-image check. A SKU or coordinate combination committed by a concurrent request after the pre-checks reached the unique index as a 500.
5. An attribute's `product_type` and `is_variant_axis` could change while links and coordinates used it, leaving product links of another type and coordinates on a non-axis attribute. Moving an attribute value to another attribute computed `value_number` against the old one (`{attribute: <integer>, value_text: "abc"}` was accepted with `value_number` null) and left `VariantAttributeValue.attribute` stale. A category move that changed a product's type kept its product-level links of the old type.
**Root cause:** Each check looked at the row being written, not at what it drags along: a subtree, bound images, the sibling variants and images that decide default and primary, the links that denormalize an attribute. The first/last decisions read sibling rows without a lock. File purges were called inline rather than after commit.
**Changed files:** `inventory/services.py`, `inventory/selectors.py`, `inventory/exceptions.py`, `inventory/views.py`, `inventory/tests/test_integrity_audit.py`, `inventory/tests/test_transaction_safety.py`, `inventory/tests/test_media_and_landing.py`
**Fix summary:**
1. The tree check adds the moved category's subtree height (`selectors.get_category_subtree_height`) to its new depth, and refuses a department change on a category with children (`INVENTORY_CATEGORY_TREE_INVALID`). It runs only when `department` or `parent` is sent.
2. `delete_variant` (atomic, product row locked) deletes bound images through `_remove_images`, the path `delete_image` now uses: files purged after commit, the primary moved to the lowest-`display_order` survivor. On a published product it refuses to remove the last active variant or the last images (`INVENTORY_PRODUCT_PUBLISH_BLOCKED`); `update_variant` refuses to deactivate the last active one. A deleted or deactivated default hands the flag to another variant (`_hand_default_to_another`).
3. Every file purge goes through `_purge_files_on_commit` (the logo, category image, image and draft paths). `delete_draft_product` is atomic and maps `ProtectedError` to `INVENTORY_PRODUCT_DELETE_BLOCKED`.
4. `_lock_product` (`select_for_update` on the product row) runs first in `create_variant`, `update_variant`, `delete_variant`, `add_image`, `update_image`, `delete_image` and `delete_draft_product`. Variant writes run in a savepoint (`_write_variant`); an IntegrityError is re-checked and becomes `VALIDATION_ERROR` under `sku` (the UniqueValidator's message) or `INVENTORY_VARIANT_COORDINATES_TAKEN`.
5. `_check_attribute_update` refuses `product_type`/`is_variant_axis` changes while the attribute is in use (`INVENTORY_ATTRIBUTE_IN_USE`, 409). `update_attribute_value` validates against the attribute the value ends on, and refuses to move a value in use (`INVENTORY_ATTRIBUTE_VALUE_IN_USE`, 409). `update_product` deletes the product-level links whose attribute is not of the new type, as DATA_CONTRACT §10 requires links to belong to the product's type (they are re-set with the bulk endpoint).
**Contract impact:** New refusals, all with existing codes; `INVENTORY_PRODUCT_PUBLISH_BLOCKED` is new on variant update and delete, and the two `*_IN_USE` codes now also answer updates. `API.md` §2, §5, §6, §7.4, §7.5, §9.1–§9.3, §10, `INTEGRATION.md` §7 and `DATA_CONTRACT.md` §2, §5–§8, §10, §12 state them. No schema change.
**Tests added/updated:** `inventory/tests/test_integrity_audit.py` — `CategoryTreeIntegrityTests`, `VariantDeleteIntegrityTests`, `FileDeletionTimingTests`, `WriteRaceMappingTests`, `AttributeEditIntegrityTests`: each failed on the old code except the four guards (a leaf move, a childless root's department, an unused attribute's reshape, a pre-check-missed combination), which pass before and after. `test_media_and_landing.py::test_deleting_an_image_deletes_its_copies` now runs the commit callbacks, since the files go after commit. PostgreSQL only (`test_transaction_safety.py`): `ConcurrentFirstVariantAndImageTests`, `ConcurrentSkuTests`, `ConcurrentLastImageDeleteTests`.
**Notes for future AI:** A rule about "the product keeps one X" or "the first X is special" needs the product row lock around the read and the write. A delete that CASCADEs to a model with files must delete those rows through the file-aware path first. When a row carries a denormalized copy of a parent (`attribute` on the link tables), moving the parent must be refused while children exist.

---

## 2026-09-27 — Integrity audit: media throttle and caching, upload metadata, tag search, staff params, usage count, Django admin

**Endpoint/module:** `GET images/<pk>/file/`, `GET brands/<pk>/logo/`, `GET categories/<pk>/image/` (`views._PublicMediaView`); image, logo and category-image uploads (`serializers._clean_image_upload`, `validators.sanitized_image_upload`); `services.build_image_derivatives` and its command; `GET public/products/` (`views.ListingSearchThrottle`, `selectors._filter_public_products`); `GET products/`, `GET variants/`; `selectors.get_attribute_values_admin`; `inventory/admin.py`
**Problem:**
1. The three media streams shared `storefront_read` (120/minute/IP) with the JSON reads, and a 100-card page loads about 100 images, so one page could spend a shopper's whole budget. A listing with `q` (substring match, possibly the trigram fallback, facets) spent only the read bucket.
2. A staff preview of a draft's image, an inactive brand's logo or an inactive category's image was sent `Cache-Control: public, max-age=86400` with no `Vary`, so a shared cache could store it and serve it to anyone.
3. Uploads were stored byte for byte, EXIF included (a phone photo's GPS position); a product image kept the client's extension, not the detected format's; brand logos and category images kept the client's filename. `build_image_derivatives` decoded any stored file whole, with no pixel cap.
4. `tags__icontains` compiles to a `LIKE` over the JSON text, so `?q=[` or `?q="` matched every product (an empty list is `[]`).
5. `?q=` with a NUL byte on the admin product and variant lists was a 500 on PostgreSQL; `?status=bogus` returned an empty page; `?featured=yes` silently meant false, as did `?in_stock=yes` on the storefront. A non-object body on `PUT products/<pk>/attributes/` was a 500.
6. `usage_count` was one correlated subquery over every product with an OR across the product-link and coordinate join paths, per row of an unpaginated list.
7. The Django admin edited `Category.parent`, `Product.status`/`category`, variant defaults and coordinates, and uploaded or deleted images and logos, all without the services' rules or file handling. Its docstring said it could not bypass them.
**Root cause:** Scopes, cache headers and parsers were set per view and drifted; the upload path validated but never sanitized; the JSON column was searched as text; the admin was registered with defaults.
**Changed files:** `inventory/views.py`, `inventory/serializers.py`, `inventory/validators.py`, `inventory/constants.py`, `inventory/services.py`, `inventory/selectors.py`, `inventory/exceptions.py`, `inventory/models.py` (docstring), `inventory/admin.py`, `inventory/management/commands/build_image_derivatives.py`, `inventory/tests/test_integrity_audit.py`
**Fix summary:**
1. The media views share `_PublicMediaView` with scope `storefront_media` (600/minute/IP, set in `core/settings/base.py`); the listing adds `ListingSearchThrottle`, which spends `storefront_search` only when `q` is present.
2. `_stream` sends `private, no-store` whenever the file is not publicly visible (a staff preview) and the day-long public header otherwise.
3. After validation, uploads are re-encoded in their own format with the EXIF orientation applied and all metadata but the ICC profile dropped, under `<uuid4 hex>.<detected ext>`. The derivative build refuses a stored file over `IMAGE_MAX_PIXELS` before decoding (`OversizeImageError`); the command reports it as skipped. Files stored earlier are not rewritten.
4. Tags are matched only when `q` has a letter or digit and no `"` or `\`: every piece of JSON syntax beside tag text is a quote, so such a query can only match inside one tag (`selectors._searchable_as_tag_text`).
5. Admin `q` goes through `validate_query_text`, `status` must be a `ProductStatus`, and every boolean parameter goes through `_parse_bool` (`_checked_flag`), refusing anything but `true`/`false`/`1`/`0` with a 400. The attribute-links and related-link bodies are validated by serializers (`ProductAttributeSetSerializer`, `RelatedLinkCreateSerializer`).
6. `usage_count` is two subqueries keyed on `attribute_value_id`: product links, plus coordinates of products with no link to the same value, so a product reaching a value both ways still counts once.
7. The admin shows service-owned fields read-only and cannot add or delete the rows the services guard; the docstring says what it is.
**Contract impact:** `API.md` header, §2, §3, §7.1, §7.9, §8.1, §9.0, §10.1, §12, §12.3, §13, §14 block; `INTEGRATION.md` §2, §3, §7, §9; `SECURITY.md` §2, §3, §7, §8. Stricter: a boolean param other than `true`/`false`/`1`/`0` is now a 400 on the public listing; a missing or malformed `to_product` is 400 instead of 404; listing searches share the autocomplete bucket.
**Tests added/updated:** `inventory/tests/test_integrity_audit.py` — `StorefrontThrottleTests`, `PreviewCacheHeaderTests`, `UploadHygieneTests`, `TagSearchTests`, `StaffListParameterTests`, `AttributeValueUsageCountTests`, `DjangoAdminReadOnlyTests`, `RelatedLinkValidationTests`, `FacetShapeTests`. Each failed on the old code except the guards that pin unchanged behaviour (a published image stays public for staff, tag text still matches, `featured=false`, the usage numbers, the facet string shapes).
**Notes for future AI:** A media response's cache header must follow the same visibility rule as its 404. Validation is not sanitization: an accepted upload still carries whatever the client put in it. Never search a JSON column with `icontains` on raw user text.

---

## 2026-09-27 — Every ticked attribute facet added a set of joins to the public listing

**Endpoint/module:** `GET /api/v1/inventory/public/products/` (`inventory.selectors._filter_public_products`, `get_listing_facets`); `?values=` parsing in `inventory.views._parse_public_filters`
**Problem:** An anonymous caller could send `?values=` ids from many attributes and make the listing, its count and every facet query multiply rows. Each attribute group joined `attribute_links` and `variants → coordinates` again, so N groups joined the product's rows N times over before `DISTINCT` collapsed them. `?values=` had no cap on the number of ids.
**Root cause:** Each group was a chained `.filter(Q(attribute_links__…) | Q(variants__coordinates__…))`. Chained filters on a multi-valued relation open a fresh LEFT JOIN per call. This is the same ORM rule as the 2026-08-18 price-filter entry; the attribute ranges had already been moved to `Exists()`, the value groups had not.
**Changed files:** `inventory/selectors.py`, `inventory/views.py`, `inventory/constants.py`, `inventory/tests/test_security_hardening.py`
**Fix summary:** Each group is now `Exists(ProductAttributeValue … product=OuterRef("pk")) | Exists(VariantAttributeValue … variant__product=OuterRef("pk"), variant__is_active=True)`. The outer query joins nothing for any number of groups. `?values=` accepts at most `PUBLIC_VALUES_MAX` (50) ids; more is a 400 `VALIDATION_ERROR`.
**Contract impact:** Same results: OR within an attribute, AND across attributes, product-level link or active-variant coordinate. The new cap is documented in `API.md` §12.3 and `INTEGRATION.md` §3.
**Tests added/updated:** `inventory/tests/test_security_hardening.py::AttributeFilterJoinTests`:
- `test_attribute_groups_add_no_joins_to_the_outer_query`: the outer query's alias map is the product table alone for one and three groups. It failed on the old code with 6 aliases for one group.
- `test_three_groups_or_within_and_across`: the semantics guard, including a second variant and a deactivated variant. It passed before and after.
- `test_values_over_the_cap_is_a_validation_error`: failed on the old code (200).
**Notes for future AI:** Any filter that is repeated once per user-chosen group must be an `Exists()`, never a chained `.filter()` across a to-many relation. Check the outer query's `query.alias_map` in a test when the join count matters.

---

## 2026-09-27 — Products under an inactive department stayed public, and so did their images

**Endpoint/module:** `inventory.selectors.publicly_visible_q` (the public listing, detail, beacon, autocomplete, facets, related products, and the customers and notifications apps that reuse it); `GET /api/v1/inventory/images/<pk>/file/` (`ProductImageFileView`)
**Problem:** `DATA_CONTRACT.md` §1 and `SECURITY.md` §1 say an inactive department takes everything under it off the public surface. A published product in an active category of an **inactive** department still listed, opened, counted a view, and appeared in autocomplete. Separately, the image stream let anyone fetch a published product's image when the product's brand, category or department was inactive.
**Root cause:** `publicly_visible_q` checked the product's status, brand and category but not `category__department`. The navigation and category lookups did check the department, so the gap only showed once a product was reached another way. The image view checked `product.status` alone rather than the shared rule.
**Changed files:** `inventory/selectors.py`, `inventory/views.py`, `inventory/tests/test_security_hardening.py`
**Fix summary:** `publicly_visible_q` adds `category__department__is_active=True`. The image stream calls the new `selectors.is_product_publicly_visible(product_id)` for non-staff callers. Staff sessions still preview any image.
**Contract impact:** Results narrow to what the contract already promised. The data contract does not say that an inactive parent category hides its active children, so the ancestor chain is not checked. That remains the documented rule: only the product's own category counts.
**Tests added/updated:** `inventory/tests/test_security_hardening.py::DepartmentVisibilityTests`:
- `test_inactive_department_hides_listing_detail_beacon_and_autocomplete`: failed on the old code (the listing still counted 1).
- `test_image_stream_follows_the_visibility_rule`: department, then brand, then a staff preview. It failed on the old code (200 for an anonymous caller).
**Notes for future AI:** `publicly_visible_q` is used by `customers` and `notifications` as well. Change the rule there, once, and every surface follows. Never re-derive visibility from `product.status` in a view.

---

## 2026-09-27 — Uploaded images had no pixel limit (decompression bombs)

**Endpoint/module:** `inventory.validators.validate_image_upload`, used by `POST products/<pk>/images/`, the brand `logo` and the category `image` on create and update
**Problem:** A small, highly compressed PNG can declare tens of millions of pixels. The byte caps (5 MB and 2 MB) do not bound it. Pillow's default `MAX_IMAGE_PIXELS` (about 89 MP) only warns until twice that, and the product-image WebP derivatives decode the whole image in the request thread after commit.
**Root cause:** The validator checked bytes and format and called `verify()`, but never looked at the declared dimensions. It relied on Pillow's defaults, which are a warning, not a limit.
**Changed files:** `inventory/validators.py`, `inventory/constants.py`, `inventory/tests/test_security_hardening.py`
**Fix summary:** After `Image.open` parses the header, and before `verify()` or any decode, width × height above `IMAGE_MAX_PIXELS` (40 MP) raises `ValidationError` (`image_too_large`). A `DecompressionBombWarning` is escalated to an error for the call, and both it and `DecompressionBombError` count as the same rejection. The format allowlist and byte caps are unchanged.
**Contract impact:** A new upload limit, reported like the other image errors: 400 `VALIDATION_ERROR` with the message under `error.details.image` or `logo`. Documented in the `API.md` file-upload block, `INTEGRATION.md` and `SECURITY.md` §2.
**Tests added/updated:** `inventory/tests/test_security_hardening.py::ImagePixelCapTests`:
- a 48 MP 1-bit PNG a few KB in size is refused by the validator and by the upload endpoint;
- a lowered `MAX_IMAGE_PIXELS` shows Pillow's warning is treated as invalid;
- an ordinary image still passes.
The first three failed on the old code.
**Notes for future AI:** The only safe place to bound decode cost is the header, before any pixel access. `Image.open` is lazy, so `.size` is free; `verify()`, `load()`, `convert()`, `exif_transpose()` and `resize()` are not.

---

## 2026-09-27 — Anonymous listing and autocomplete params reached the database raw (500s)

**Endpoint/module:** `GET /api/v1/inventory/public/products/` (`inventory.views._parse_public_filters`, `_parse_attribute_ranges`); `GET /api/v1/inventory/public/search/autocomplete/`
**Problem:** On PostgreSQL, `?q=%00`, `?category=%00`, `?department=%00`, `?brands=%00` and autocomplete `?q=a%00` raised a `DataError` because text values cannot contain NUL. `?price_min=Infinity` raised Django's own `ValidationError`, which DRF does not translate. `?price_min=1e999999`, and `?attr.<code>_min=` beyond the column's range, overflowed the numeric column. Each was a 500 for an anonymous caller. `q` had no length limit.
**Root cause:** The parser only checked that prices were non-negative `Decimal`s and that range bounds were finite. Nothing checked text for NUL or bounded a number by the column it is compared with.
**Changed files:** `inventory/validators.py`, `inventory/views.py`, `inventory/constants.py`, `inventory/tests/test_security_hardening.py`
**Fix summary:**
- `validators.validate_query_text` refuses NUL in `q`, `category`, `department` and `brands` before any lookup, and caps `q` at `PUBLIC_QUERY_MAX_LENGTH` (200) characters on the listing and in autocomplete.
- `validators.parse_decimal_bound` requires a finite number within the compared field's `max_digits`/`decimal_places`: `ProductVariant.price` (at most 9999999999.99, non-negative) for `price_min`/`price_max`, and `AttributeValue.value_number` (magnitude at most 999999999.999) for `attr.<code>_min/_max`.
- Every rejection is a 400 `VALIDATION_ERROR` naming the parameter in `error.details`.
**Contract impact:** Inputs that used to 500 are now 400. Messages for a non-number `price_min` changed from "Must be a non-negative number." to "Must be a number." The code is the same.
**Tests added/updated:** `inventory/tests/test_security_hardening.py::PublicParamValidationTests`:
- NUL in each text param, with the category and department lookups asserted never called;
- the `q` cap;
- `Infinity`, `NaN`, `1e999999`, `10000000000` and `-1` on both price bounds;
- the attribute-range column bound;
- autocomplete NUL and length.
All failed on the old code: 200s on SQLite, where NUL is harmless, and 500s for `Infinity` and the range bound.
**Notes for future AI:** SQLite accepts NUL and has no numeric overflow, so the SQLite suite cannot show these 500s. The tests assert the validation contract instead, which holds on both backends. Bound every numeric filter by the field it is compared with, not by a guess.

---

## 2026-09-27 — Staff variant and catalogue endpoints answered bad input with 500s

**Endpoint/module:** `POST products/<pk>/variants/`, `PATCH variants/<pk>/` (`VariantWriteSerializer`, `services.create_variant`); `GET products/?brand=`, `GET attributes/?product_type=`, `GET attribute-values/?attribute=`; `PUT products/<pk>/attributes/`
**Problem:**
1. With `MBA-M3` stored, creating or renaming a variant to `mba-m3` hit the SKU unique index: `IntegrityError`, 500.
2. A second variant created without `attribute_value_ids` on the same product collided on `uniq_variant_coordinates_per_product` with key `""`: 500. So did a variant **with** coordinates created beside a coordinate-less one, because every insert started at key `""`.
3. A non-UUID `brand`, `product_type` or `attribute` query parameter raised Django's `ValidationError`, and a non-string element in `attribute_value_ids` raised `TypeError` or `ValidationError`: all 500s.
**Root cause:**
1. The model's `UniqueValidator` compared the raw SKU; only the service uppercased it.
2. `create_variant` inserted with the default key and only called `set_variant_coordinates`, the one place the key was checked, when coordinates were given.
3. The views passed raw query values into ORM filters on UUID columns.
**Changed files:** `inventory/serializers.py`, `inventory/services.py`, `inventory/selectors.py`, `inventory/validators.py`, `inventory/views.py`, `inventory/tests/test_security_hardening.py`
**Fix summary:**
1. The serializer's `sku` field is an `UppercaseCharField`, which uppercases in `to_internal_value`, before the generated validators run. A duplicate in any case is now the model's 400 `VALIDATION_ERROR` under `details.sku`. A `validate_sku` method would run after the `UniqueValidator` and could not do this.
2. `create_variant` derives the final `coordinates_key` first, whether or not coordinates were given, refuses a taken key with `INVENTORY_VARIANT_COORDINATES_TAKEN` (400), and inserts the row with that key.
3. `validators.parse_uuid` checks the three query parameters (`views._uuid_param`) and each `attribute_value_ids` element. A bad value is a 400 `VALIDATION_ERROR` naming the field. The attribute-value lookup moved into `selectors.get_attribute_values_by_ids`.
**Contract impact:** 500s become documented 400s. A variant with coordinates beside a coordinate-less one now succeeds.
**Tests added/updated:** `inventory/tests/test_security_hardening.py::StaffInputTests`:
- lowercase duplicate SKU on create and on update;
- second coordinate-less variant, through the endpoint and the service;
- a coordinated variant beside a bare one;
- the three query parameters;
- `attribute_value_ids` elements `"not-a-uuid"` and `{"id": 1}`.
All failed on the old code with 500s.
**Notes for future AI:** A `ModelSerializer`'s generated `UniqueValidator` runs inside the field, before `validate_<field>`. Normalise in the field (`to_internal_value`) if uniqueness must see the normalised value. A unique key the service derives must be derived and checked on every path that writes it, including the path with nothing to derive.

---

## 2026-09-26 — Public reads refused a shopper's token, listed hidden brands, and search was not typo-tolerant

**Endpoint/module:** every `GET /api/v1/inventory/public/*` route, `POST public/products/<slug>/view/`, the two media routes (`images/<pk>/file/`, `brands/<pk>/logo/`); `inventory.selectors.list_products_public`, `get_published_product_by_slug`, `search_autocomplete`
**Problem:** The storefront reported three defects (ROADMAP.md §18, requests 0.1, 0.2, 0.7).
1. A signed-in shopper's browser sends its customer JWT on every call, and every public read answered it with 401 `AUTHENTICATION_FAILED`. The contract said public endpoints "never return these". The storefront had to strip the header from public calls by hand.
2. A published product under an **inactive** brand or category still listed, opened and appeared in brand facets. `API.md` §12 said only active brands and categories are exposed; only the `?brands=` filter checked it.
3. `INTEGRATION.md` promised typo-tolerant search, but the code was a plain `icontains`, so `thinkpda` found nothing.
**Root cause:**
1. The public views set `permission_classes = [AllowAny]` but no `authentication_classes`, so DRF ran the project default, the staff `SessionBoundJWTAuthentication`. `AllowAny` does not stop authentication from running first. A customer token has no `user_id` claim, and the authenticator raises rather than returning `None`. No test ever sent a customer token to a public route.
2. `_public_product_base` filtered on `status` alone; the brand check lived only in the `brand_slugs` branch.
3. The trigram GIN indexes were built for search and the contract was written from the intent. No query ever used similarity.
**Changed files:** `inventory/views.py`, `inventory/selectors.py`, `inventory/constants.py`, `authenticate/authentication.py`, `inventory/registry.py`, `core/tests/test_public_routes_ignore_tokens.py`, `inventory/tests/test_public.py`, `inventory/tests/test_search_typo_tolerance.py`
**Fix summary:**
1. The JSON public views and the beacon declare `authentication_classes: list = []`. The media routes use the new `OptionalStaffJWTAuthentication`, which authenticates a valid staff session and returns `None` for any other token, so draft previews keep working.
2. One rule, `selectors.publicly_visible_q(prefix)`: published, active brand, active category. It backs the base, detail, related, beacon and autocomplete. customers applies the same rule to the wishlist and recently-viewed reads.
3. After the substring pass, an `EXISTS` probe decides. With no hit, products whose product or brand name has trigram word similarity ≥ 0.5 match, ranked by similarity unless `ordering` is given. SQLite has no pg_trgm, so the fallback runs on PostgreSQL only.
**Contract impact:** Public routes ignore tokens (§28 item 4, owner-approved 2026-09-26), and results narrow to what the contract already promised. `ordering` absent now means relevance for a fuzzy result. No field renamed or removed. Endpoint versions bumped in `registry.py`.
**Tests added/updated:**
- `core/tests/test_public_routes_ignore_tokens.py`: every public route with a customer token and with garbage returns 200. A customer token cannot preview a draft; a staff token still can. Failed on the old code (23 subtests).
- `inventory/tests/test_public.py::test_inactive_brand_or_category_hides_its_products`
- `inventory/tests/test_search_typo_tolerance.py` (PostgreSQL only): misspelled product and brand names, an unrelated word, substring precedence, a chosen ordering, and autocomplete.
**Notes for future AI:** `AllowAny` is a permission, not an authentication setting. A public view that should tolerate any header needs `authentication_classes = []` as well; the customers app already did this for its own public views. When a rule like "active brands only" is stated in a contract, give it one named selector and use it everywhere; a rule applied in one branch is a rule applied nowhere.

---

## 2026-09-26 — A migration test left the schema rolled back for the rest of the suite

**Endpoint/module:** `inventory/tests/test_balance_after.py::BackfillMigrationTests::test_migration_reverses_and_reapplies_with_the_same_result` (test code only)
**Problem:** With migration `0003_stock_risk_and_product_views` added, the PostgreSQL suite failed in a later test (`ConcurrentFirstViewTests`) with `relation "inventory_productviewdaily" does not exist`. The failing test passed on its own. No product code was wrong.
**Root cause:** The migration test rolls inventory back to `0001` and re-applies it only up to the hardcoded `0002_stockmovement_balance_after`. That was the latest migration when the test was written, so the round trip ended where it started. With 0003 in place, the round trip dropped 0003's tables and left them missing for every later test on the same database.
**Changed files:** `inventory/tests/test_balance_after.py`
**Fix summary:** The test registers a cleanup that migrates to the current leaf nodes (`executor.loader.graph.leaf_nodes()`), so the schema is left as found whatever migrations exist later.
**Contract impact:** None.
**Tests added/updated:** the test above; the full PostgreSQL stage now passes with it running before `ConcurrentFirstViewTests`.
**Notes for future AI:** A test that migrates backwards must restore the latest state, never a named migration. A hardcoded target is correct only until the next migration lands, and the failure then appears in an unrelated test.

---

## 2026-09-26 — Deleting a brand left its logo file on disk

**Endpoint/module:** `DELETE /api/v1/inventory/brands/<pk>/` (`inventory.services.delete_taxonomy_record`)
**Problem:** A deleted brand's logo stayed in `MEDIA_ROOT/inventory/brands/`, unreferenced for good. It was the last orphan path after the removal and replacement fix earlier the same day.
**Root cause:** Django never deletes a `FileField`'s file when the row is deleted, and the generic taxonomy delete had no brand-specific step. The product delete already purges its images.
**Changed files:** `inventory/services.py`, `inventory/tests/test_admin_reads.py`
**Fix summary:** For a brand, the service reads the logo name before deleting. It purges the file in `transaction.on_commit`, and only after `_delete_guarded` succeeds. A delete refused as in use (409) raises before the purge is scheduled, so the file stays.
**Contract impact:** None to response shapes. `API.md` §3, `INTEGRATION.md` and `DATA_CONTRACT.md` §3 state the purge.
**Tests added/updated:** `BrandDeletePurgesLogoTests`: the delete purges the file (failed against the old code), and a refused delete keeps it.
**Notes for future AI:** Every path that ends a file's reference must purge the file after commit: replace, clear and delete. If a model gains a new file field, check all three.

---

## 2026-09-26 — `rebuild_stock_cache` could overwrite the stock it was repairing

**Endpoint/module:** `inventory.services.rebuild_stock_cache` (`python manage.py rebuild_stock_cache`)
**Problem:** The repair tool read a variant's ledger sum, then wrote `stock_cached`, with no lock in between. A movement committed in that gap (a sale, a goods receipt) was overwritten, so running the tool during trading could create the drift it exists to fix. This was ROADMAP.md §3.7 (P1), recorded 2026-08-18. No occurrence has been observed.
**Root cause:** The function was written as a batch job, as though nothing else writes stock while it runs. Every normal writer goes through `record_stock_movement`, which locks the variant row. The repair tool bypassed that lock.
**Changed files:** `inventory/services.py`, `inventory/tests/test_transaction_safety.py` (new), `inventory/tests/test_balance_after.py` (new)
**Fix summary:** Each variant is repaired in its own transaction, holding the same `select_for_update` row lock. A concurrent movement waits for the repair to commit, then applies on top of the corrected value. The same pass also repairs the new `balance_after` column, because extending the unlocked version would have widened the race.
**Contract impact:** None to any endpoint. The command's output and flags are unchanged. It now also corrects `balance_after`.
**Tests added/updated:** `inventory/tests/test_transaction_safety.py::RebuildVersusConcurrentMovementTests` (PostgreSQL only):
- a movement started while the rebuild holds the lock must park on the lock (checked through `pg_stat_activity`) and survive it: final `stock_cached` 15, with the ledger reading `(10, 10), (5, 15)`;
- it fails against the old service.

`inventory/tests/test_balance_after.py::RebuildRepairsBalanceTests` covers the repair and that a second run corrects nothing.
**Notes for future AI:** A maintenance command that writes to a table the request path also writes must take the request path's lock. A batch job that assumes nothing else is writing is wrong for any command an operator might run during business hours.

---

## 2026-09-26 — A removed or replaced brand logo left its file in storage; the low-stock list was N+1

**Endpoint/module:** `PATCH /api/v1/inventory/brands/<pk>/` (`inventory.services.update_taxonomy_record`); `GET /api/v1/inventory/variants/low-stock/` (`inventory.selectors.list_low_stock_variants`)
**Problem:** There were two separate defects, both found while building the admin-portal reads.
1. Sending `logo: null` removed a brand's logo in the database, and uploading a new logo replaced it, but in both cases the old file stayed on disk. Nothing referenced it again, so every logo change leaked a file. The frontend request (3.9) said logos "can only be replaced". Removal already worked; it was untested and undocumented.
2. The low-stock list serialized each variant's `coordinates` without prefetching them, which cost three queries per row.
**Root cause:**
1. `update_taxonomy_record` is a generic `setattr` + `save()` for five resources. Django does not delete a `FileField`'s previous file when the field changes, and the generic path had no brand-specific step. The draft-product delete (`services.py`) and image delete already purge their files explicitly; the logo path had simply never been given the same step.
2. `list_low_stock_variants` used `select_related("product")` but no `prefetch_related` for coordinates. `get_variant_admin` had the prefetch; the list selector did not copy it.
**Changed files:** `inventory/services.py`, `inventory/selectors.py`, `inventory/tests/test_admin_reads.py`
**Fix summary:**
1. When a brand's `logo` changes, the service remembers the old file name and deletes it in `transaction.on_commit`. A rolled-back update keeps both the old reference and the old file.
2. The low-stock selector now prefetches `coordinates__attribute_value__attribute`, like `get_variant_admin`. The new catalogue-wide variant list shares the same base (`_variant_admin_base`).
**Contract impact:** None to response shapes. `API.md` §3 and `INTEGRATION.md` now state that `logo: null` removes the logo and that the previous file is purged.
**Tests added/updated:** `inventory/tests/test_admin_reads.py`:
- `BrandLogoRemovalTests`: removal, replacement, and an unrelated edit that must keep the file. The removal and replacement tests failed against the old service.
- `LowStockProductFieldsTests`: asserts a constant query count as rows grow.
**Notes for future AI:** A `FileField` change never deletes the old file. Every path that clears or replaces one must delete it, after commit, as the image and product-delete paths already do. And when a list selector and a detail selector feed the same serializer, the list needs every prefetch the detail has.

---

## 2026-08-18 — Storefront price and stock filters were satisfied by different variants

**Endpoint/module:** `GET /api/v1/inventory/public/products/` (`inventory.selectors.list_products_public`)
**Problem:** `?price_min=100000&price_max=200000` returned products that have no variant in that range at all — a product with a 50,000 variant and a 500,000 variant matched, because the lower bound was satisfied by one variant and the upper bound by the other. `?in_stock=true` combined with a price bound had the same defect in a worse form: a product could be listed as "in stock under 60,000" when the cheap variant was out of stock and the in-stock one cost 500,000. Shoppers were shown, and could click into, products that do not exist at the price they filtered for.
**Root cause:** `price_min`, `price_max` and `in_stock_only` were three chained `.filter()` calls against the multi-valued `variants` relation. Django opens a *separate* JOIN for each such call, so the three conditions bind to three independent variant rows rather than to one. The equivalent single-`.filter()` form would have been correct; the difference is invisible in the source unless you know the ORM rule.
**Changed files:** `inventory/selectors.py`, `inventory/tests/test_public.py`
**Fix summary:** The three conditions are composed into one `Q` and applied through an `Exists()` subquery over `ProductVariant` correlated on `product`, so every condition must hold on the same row. This also removes the join-multiplication the trailing `.distinct()` was compensating for.
**Contract impact:** No shape change; the endpoint returns strictly fewer, correct results. `API.md` §5.3 gained an explicit statement of the semantics ("one variant must satisfy every price and availability condition"), which was previously left implicit — and being implicit is what let the defect survive review.
**Tests added/updated:** `inventory/tests/test_public.py::MultiVariantFilterTests` — a two-variant product straddling the range, covering the spanning case, the containing case, open-ended bounds, and the price-plus-stock combination. Verified to fail against the pre-fix code (2 of 4).
**Notes for future AI:** Every pre-existing listing test used single-variant products, where this bug is structurally invisible. When a model has a one-to-many relation, a filter test built on a one-to-one fixture proves nothing about the many case. Chained `.filter()` calls across a multi-valued relation are the ORM behaviour to watch for; `Exists()` with `OuterRef` is the fix that keeps conditions on one row.
