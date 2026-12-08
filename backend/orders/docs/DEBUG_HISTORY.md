# Debug History — Orders

## 2026-12-08 — A checkout waiting for stock held the order counter every other checkout needed

**Endpoint/module:** `POST /api/v1/orders/checkout/`, `POST /api/v1/orders/admin/orders/` (`orders.services._create_order`, `_allocate_order_number`)
**Problem:** ROADMAP.md §3.5. Placement allocated the order number first, taking the year's `OrderCounter` row lock, and only then locked the variant rows to consume stock. The counter lock is held until commit, so a checkout parked on a busy variant (another order or a restock of the same item) made every other checkout in the system queue behind it, whatever it was buying.
**Root cause:** A global lock was taken before the contended, per-item locks instead of after them.
**Changed files:** `orders/services.py`, `inventory/services.py`, `orders/tests/test_transaction_safety.py`
**Fix summary:** `_create_order` locks every ordered variant first, in the shared `variant_lock_key` order, through the new `inventory.services.lock_variant_for_sale`, and allocates the number afterwards. From the allocation to commit there are only inserts. Lock order is now customer → cart → coupon → variants → order counter. Numbering stays gap-free and sequential.
**Contract impact:** None.
**Tests added/updated:** PostgreSQL-only `test_transaction_safety.py::OrderCounterNotHeldWhileWaitingTests`: a checkout parked on a locked variant no longer blocks a checkout of another variant, which takes the earlier number. It fails against the old order ("the second checkout queued behind the first one's counter lock").
**Notes for future AI:** Take a lock every request shares (a counter, a singleton) last, after every lock you might wait for.

---

## 2026-09-27 — Checkout could place an order on an account being deleted

- **Endpoint/module:** `POST /api/v1/orders/checkout/` (`orders.services.checkout`).
- **Problem:** account deletion checked the customer's open orders, then anonymized the account; checkout locked only the cart. A checkout committing between the two left an open order on an anonymized account, and a checkout whose request authenticated before a deletion committed still placed its order.
- **Root cause:** the two paths shared no lock.
- **Changed files:** `orders/services.py`; tests in `orders/tests/test_audit_fixes.py`. The customers side (`lock_customer_for_update`, the deletion guards re-run under it) is in `customers/docs/DEBUG_HISTORY.md`.
- **Fix summary:** checkout locks the customer row first, before the cart and any stock row, reads the locked row, and refuses a blocked or deleted account with `ORDERS_PLACE_CUSTOMER_INACTIVE`.
- **Contract impact:** a new documented 400 on checkout; no shape change.
- **Tests added/updated:** `CheckoutDeletedAccountTests.test_checkout_refuses_an_account_deleted_after_the_request_began` (red: `CheckoutError not raised`; green after); customers' Postgres `DeletionVersusCheckoutTests`.
- **Notes for future AI:** lock order is customer, then cart, then variants (`variant_lock_key`). Any new path that touches a customer's orders and cart must take them in that order.

---

## 2026-09-27 — Checkout deleted cart lines it had not ordered, and a quantity change during checkout was a 500

**Endpoint/module:** `POST /api/v1/orders/checkout/`, `POST /api/v1/orders/cart/items/`, `PATCH /api/v1/orders/cart/items/<id>/`, `POST /api/v1/orders/mine/<id>/reorder/` (`orders.services.checkout`, `add_cart_item`, `update_cart_item`, `reorder`)
**Problem:** Checkout locked the cart row, read its lines, placed the order, then ran `cart.items.all().delete()`. A line added from another tab after the read was deleted without being ordered. A quantity change to a line checkout had just ordered failed its save with "Save with update_fields did not affect any rows" — a 500.
**Root cause:** Only checkout took the cart row lock; the cart writes did not, so they ran inside checkout's window. And the final delete removed whatever the cart held at that moment rather than what was ordered.
**Changed files:** `orders/services.py`, `orders/views.py`, `orders/exceptions.py`, `orders/selectors.py`, `orders/tests/test_audit_fixes.py`, `orders/tests/test_transaction_safety.py`
**Fix summary:** Checkout deletes only the ordered line ids. `add_cart_item`, `update_cart_item` and `reorder` take the cart row lock first (`services._lock_cart`), so they queue behind a running checkout. `update_cart_item` re-reads the line under the lock and raises `CartItemGoneError` when it is gone; the view answers `NOT_FOUND` (404).
**Contract impact:** No shape change. A vanished line's quantity change is now 404, not 500; checkout's side effect reads "removes the ordered lines". `API.md` §1.2/§1.3/§2.1 and `INTEGRATION.md` §7.
**Tests added/updated:** `test_audit_fixes.py::CheckoutCartRaceTests` (both failed before the fix: the added line was deleted; `NotUpdated` raised). PostgreSQL-only `test_transaction_safety.py::CartWritesDuringCheckoutTests` (a real second connection parks on the cart lock).
**Notes for future AI:** A lock only serializes the paths that take it. When one path locks a parent row to protect its children, every writer of those children must take the same lock.

---

## 2026-09-27 — Staff could place orders for blocked or deleted customers

**Endpoint/module:** `POST /api/v1/orders/admin/` (`orders.services.place_order_for_customer`)
**Problem:** A phone order could be placed for a customer the store had blocked, or one who had deleted the account. It consumed stock and emailed nobody.
**Root cause:** The view resolves the customer with `customers.selectors.get_customer_by_id`, which filters nothing, and the service checked neither `is_active` nor `deleted_at`.
**Changed files:** `orders/services.py`, `orders/constants.py`, `orders/tests/test_audit_fixes.py`
**Fix summary:** The service refuses such a customer with the new `ORDERS_PLACE_CUSTOMER_INACTIVE` (400, `details.customer`) before anything is written.
**Contract impact:** One new error code. `API.md` §4.2 and the error table; `INTEGRATION.md` §6/§7.
**Tests added/updated:** `InactiveCustomerPlacementTests` (blocked; deleted) — both placed an order before the fix.
**Notes for future AI:** Checkout never needed this: the customer authenticator already refuses blocked and deleted accounts. A staff path that takes a customer id has no such gate.

---

## 2026-09-27 — Products under an inactive brand, category or department could still be ordered

**Endpoint/module:** cart add and view, reorder, checkout, staff placement (`orders.services`, `orders.serializers.cart_line_unavailable_reason`)
**Problem:** The storefront hides a product whose brand, category or department is inactive, but orders only checked "variant active and product published". Such a product could be carted, shown as available and ordered.
**Root cause:** Four copies of a narrower orderability test instead of inventory's rule (`inventory.selectors.publicly_visible_q`).
**Changed files:** `orders/services.py`, `orders/selectors.py`, `orders/serializers.py`, `orders/tests/test_audit_fixes.py`
**Fix summary:** One rule, `services.unorderable_reason(variant, product_on_sale=…)`, where `product_on_sale` is inventory's `publicly_visible_q`: annotated on cart and order lines by the selectors (no query per line), or read with `is_product_publicly_visible` for add and staff placement. Such a line reports `unpublished`.
**Contract impact:** No new value: `unpublished` now also covers an inactive brand, category or department. `API.md`, `INTEGRATION.md` §2/§4/§6/§7, `DATA_CONTRACT.md` §2/§3.
**Tests added/updated:** `StorefrontOrderabilityTests` (add, cart line + checkout, staff placement, reorder) — all four failed before the fix.
**Notes for future AI:** When another app owns a visibility rule and exports it as a `Q`, use the `Q`. A local restatement drifts the day the rule gains a condition.

---

## 2026-09-27 — The Django admin could edit an order's fee, channel and notes, and delete its lines

**Endpoint/module:** `orders/admin.py` (`OrderAdmin`, `OrderItemInline`)
**Problem:** `delivery_fee`, `channel`, `customer_note` and `staff_note` were editable, and order lines deletable, in the Django admin. A fee edited there left `grand_total` and `payment_status` stale and wrote no timeline row, audit event or email; a deleted line left the order's totals and the stock ledger wrong.
**Root cause:** The read-only list was written field by field and missed four fields; the inline blocked adding but not deleting.
**Changed files:** `orders/admin.py`, `orders/tests/test_audit_fixes.py`
**Fix summary:** Every `Order` field is read-only, orders cannot be added or deleted in the admin, and the line inline cannot add or delete.
**Contract impact:** None to the API.
**Tests added/updated:** `AdminLockdownTests` (failed before: four editable fields).
**Notes for future AI:** Derive admin read-only lists from `_meta.fields` for models whose every change must go through a service.

---

## 2026-09-27 — `seed_demo_orders --remove` crashed on an order with a linked refund

**Endpoint/module:** `orders/management/commands/seed_demo_orders.py`
**Problem:** Removing the demo orders raised `ProtectedError` when a demo shopper's order held a linked reversal (added by hand while testing).
**Root cause:** `PaymentRecord.reverses` is `PROTECT`. Deleting the order cascades to both payments, but Django refuses to delete the reversed payment while a reversal still points at it, even when the reversal is being deleted too.
**Changed files:** `orders/management/commands/seed_demo_orders.py`, `orders/tests/test_audit_fixes.py`
**Fix summary:** The removal deletes the order's reversing records first, then the order. The seed also checks out with `expected_total` and records money received before walking the status path (refunds after), since a returned order no longer accepts a positive payment.
**Contract impact:** None.
**Tests added/updated:** `SeedRemoveTests` (failed with `ProtectedError` before the fix).
**Notes for future AI:** `PROTECT` is checked per relation, not per deletion set; `RESTRICT` would allow it. Delete the protecting rows first.

---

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
