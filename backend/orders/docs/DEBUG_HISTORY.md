# Debug History — Orders

## 2026-09-27 — A cancel/return and a concurrent checkout over the same variants could deadlock

**Endpoint/module:** `orders.services.transition_order` (the `cancelled`/`returned` restock), behind `POST /api/v1/orders/mine/<pk>/cancel/` and `POST /api/v1/orders/admin/<pk>/transition/`; also `seed_demo_orders --remove`
**Problem:** Placement locked variant rows in ascending `str(variant.id)` order. The restock on cancel/return walked `order.items` in `created_at` (cart) order. Take an order carted B-then-A. Its cancel held B's row lock and wanted A, while a concurrent checkout of A and B held A and wanted B. PostgreSQL aborted one of them with a deadlock, which surfaced as a 500.
**Root cause:** Two paths that take the same row locks did not agree on the order to take them in. The sort key lived inline in `_build_order` only.
**Changed files:** `orders/services.py`, `orders/management/commands/seed_demo_orders.py`, `orders/tests/test_orders.py`, `orders/tests/test_transaction_safety.py`, `orders/docs/API.md`
**Fix summary:** `services.variant_lock_key(variant_id)` (`str(variant_id)`) is the one lock order. Placement sorts its lines by it. The cancel/return restock sorts the order's items by it before calling `restore_stock`. The demo seed's `--remove` restock does the same. These are the only multi-variant stock paths in `orders`: payments, fees and notes move no stock, and there is no partial return or staff line edit.
**Contract impact:** None. The same ledger rows are written, only in a deterministic order. `API.md` 1.8.1 notes the lock order.
**Tests added/updated:** `orders/tests/test_orders.py::TestStockLockOrder` places an order whose cart order is descending by variant id and asserts the order of the inventory hook calls. The cancel and return restock tests failed against the old code, and the placement one guards the existing sort. PostgreSQL only: `orders/tests/test_transaction_safety.py::ConcurrentCancelAndCheckoutTests` pauses a cancel after its first restock lock, starts a placement of the same two variants, waits until the placement is blocked on a row lock, then releases. Both must succeed, and both variants must end at 9.
**Notes for future AI:** Any new code in any app that takes row locks on several variants in one transaction (partial returns, staff line edits, bulk stock adjustments) must sort by `orders.services.variant_lock_key` or by the same `str(id)` key. SQLite cannot show a deadlock, so pair the SQLite call-order test with a `test_transaction_safety.py` race.

---

## 2026-09-26 — The customer's order timeline exposed staff usernames; an empty cart total was "0"

**Endpoint/module:** `GET /api/v1/orders/mine/<pk>/` (`OrderDetailSerializer.timeline`); `GET /api/v1/orders/cart/` (`CartView`)
**Problem:** The storefront reported two defects (ROADMAP.md §18, requests 5.8 and 0.6).
1. A customer's own order timeline carried the staff member's username in `actor_label` on every staff step, fee change and staff placement. The storefront had been ignoring the field and showing "Store".
2. An empty cart returned `"total": "0"`, while every other money field is a two-place string.
**Root cause:**
1. The customer and staff detail serializers shared one `StatusLogSerializer`, and the log stores the username for staff steps. `INTEGRATION.md` 1.0.1 had documented "staff actor_label = username" without separating the customer view.
2. `sum()` over an empty generator returns the int `0`.
**Changed files:** `orders/serializers.py`, `orders/constants.py`, `orders/views.py`, `orders/registry.py`, `orders/tests/test_orders.py`
**Fix summary:**
1. A new `CustomerStatusLogSerializer` returns `STAFF_ACTOR_PUBLIC_LABEL` ("Store") for `staff` rows. `OrderDetailSerializer` uses it, and `OrderAdminDetailSerializer` declares the raw `StatusLogSerializer` explicitly so staff keep the name.
2. The sum starts from `Decimal("0.00")`.
**Contract impact:** The value of `actor_label` changes for staff rows on the customer detail only (CHANGELOG `### Changed`; nothing is released yet). The empty total is now two places. `API.md` §3.2 and `INTEGRATION.md` §4 are updated.
**Tests added/updated:** `orders/tests/test_orders.py`: `test_customer_timeline_names_the_store_not_the_staff_user`, `test_empty_cart_total_has_two_places`.
**Notes for future AI:** A staff-only fact can reach a customer through a shared nested serializer. When a detail serializer subclasses the customer one, re-declare every nested field whose content differs by audience, on both sides.

---

## 2026-09-26 — Orders placed in the first 5¾ hours of 1 January got the previous year's number

**Endpoint/module:** order placement (`orders.services._allocate_order_number`), which serves checkout and staff placement
**Problem:** An order placed between 00:00 and 05:45 NPT on 1 January was numbered `MW-<previous year>-…`, and it continued the previous year's sequence.
**Root cause:** The year came from `timezone.now().year`, the UTC clock. Nepal is UTC+05:45, so the first 5¾ hours of a Nepali new year are still the old year in UTC. Every other date rule in this app uses Nepal-time days (§39.5); this one line did not.
**Changed files:** `orders/services.py`, `orders/tests/test_admin_console.py`
**Fix summary:** The year is `core.nepal.calendar.nepal_today().year`. `OrderCounter` rows stay keyed by Gregorian year, so no data changes and there is no collision at deploy time: the two clocks agree on the year except in that window.
**Contract impact:** `API.md`, `INTEGRATION.md` and `DATA_CONTRACT.md` state the Nepal-time year. The `INTEGRATION.md` §9 gap that described the old behavior is removed.
**Tests added/updated:** `OrderNumberYearTests` pins Nepal's date at 1 Jan 2027 and asserts `MW-2027-000001`, `…000002`. Both tests failed against the old code.
**Notes for future AI:** `timezone.now().year`, `.month` and `.date()` are UTC. In this project any calendar value a person sees must come from `nepal_today()` or an NPT-localized datetime.

---

## 2026-08-18 — Concurrent checkout placed two orders from one cart and consumed stock twice

**Endpoint/module:** `POST /api/v1/orders/checkout/` (`orders.services.checkout`)
**Problem:** `checkout()` read the cart's items, placed the order, then emptied the cart — all inside one transaction, but with nothing locking the cart. Two concurrent calls therefore both read the same items and both ran a full placement: two orders, two order numbers, stock consumed twice, two `order_placed` activity rows. A double-clicked button or a client retry after a slow response is enough to trigger it; the customer is billed once and shipped twice.
**Root cause:** The transaction guaranteed each placement was atomic, which is a different property from two placements being mutually exclusive. `@transaction.atomic` prevents a half-written order; it does not prevent two complete ones. The stock ledger's own row lock (`inventory.services.record_stock_movement`) correctly stopped the stock going negative, so the symptom was two valid-looking orders rather than a crash — which is why nothing downstream noticed.
**Changed files:** `orders/services.py`, `orders/views.py`, `orders/constants.py`, `core/settings/base.py`, `orders/tests/test_transaction_safety.py` (new)
**Fix summary:** `checkout()` now re-fetches the cart under `select_for_update()` before reading its items, so concurrent calls serialize. The loser wakes to an emptied cart and is refused with `ORDERS_CART_EMPTY` (400) instead of placing a second order. `CheckoutView` additionally gained a scoped throttle (`orders_checkout`, 20/minute) — the lock makes a duplicate order impossible, the throttle stops a client hammering the attempt.
**Contract impact:** No shape change. One new observable behaviour: a duplicate submission now returns `ORDERS_CART_EMPTY` rather than a second `201`, and the endpoint can return `429`. `API.md` §2.2 and `INTEGRATION.md` §7 updated.
**Tests added/updated:** `orders/tests/test_transaction_safety.py::ConcurrentCheckoutTests` — PostgreSQL-only, two threads, with the second confirmed to actually park on the lock by polling `pg_stat_activity` before release. Asserts one order, `stock_cached` decremented once, and exactly one negative `StockMovement`. Verified to fail against the pre-fix code.
**Notes for future AI:** SQLite compiles `select_for_update()` to nothing, so the default suite cannot prove any lock works — a race test there passes just as happily against unlocked code. Concurrency regressions belong in a `test_transaction_safety.py` guarded on `connection.vendor` and run by `scripts/ci.sh test-postgres`. Also: `mock.patch` rebinds a module global, so entering it *inside* worker threads races on the restore and leaks the mock into the next test. Patch from the main thread around the thread lifecycle.

---

## 2026-08-18 — Cancel/return `reason` bypassed validation and was silently truncated

**Endpoint/module:** `POST /api/v1/orders/mine/<id>/cancel/`, `POST /api/v1/orders/mine/<id>/return/` (`orders.views.MyOrderCancelView`, `MyOrderReturnView`)
**Problem:** Both views read the customer's `reason` straight out of `request.data` and sliced it to 255 characters. Three consequences: an over-long reason was silently cut instead of rejected (every other text field in the project returns `VALIDATION_ERROR`), the value skipped the Unicode normalization §39.2 requires of user-entered text, and the view performed inline validation, which §6 assigns to serializers ("never pass raw request dicts into services").
**Root cause:** The two endpoints take a one-field body, and the field was read inline rather than through a serializer — the shortcut looked harmless because the value only lands in a log row. Normalization was added to these call sites in an earlier session, which fixed the encoding half but left the truncation and the layering intact.
**Changed files:** `orders/serializers.py` (new `ReasonSerializer`), `orders/views.py`, `orders/tests/test_orders.py`
**Fix summary:** Both views now deserialize with `ReasonSerializer` — `CharField(max_length=255, required=False, allow_blank=True, default="")` with a normalizing `validate_reason`. An over-long reason returns `VALIDATION_ERROR` (400) with `reason` in `error.details` and the order is left untouched; an omitted reason is still valid and yields an empty note.
**Contract impact:** A behaviour change on one edge case: a `reason` longer than 255 characters used to succeed (truncated) and now returns 400. It is a correction, not a regression — the old behaviour silently discarded customer-visible text — and no client exists yet (no frontend has been built against this API), so nothing depended on it. `API.md` §3.3/§3.4 and `INTEGRATION.md` §9 updated; the gap entry describing the old behaviour is removed.
**Tests added/updated:** `test_cancel_reason_over_length_is_rejected_not_truncated` (400 + order stays `pending`), `test_cancel_reason_is_unicode_normalized` (NFD input stored as NFC in the timeline note), `test_cancel_without_reason_still_works`.
**Notes for future AI:** "It is only one small field" is how request bodies escape validation. Any body field, however small, goes through a serializer — that is what makes max-length, normalization, and the error envelope automatic and consistent.
