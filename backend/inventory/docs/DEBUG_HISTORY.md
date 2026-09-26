# Debug History — Inventory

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
