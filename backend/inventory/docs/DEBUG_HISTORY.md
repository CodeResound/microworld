# Debug History — Inventory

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
