# Security — Orders

**Owner app:** `orders`
**Version:** 1.0.0
**Status:** Active
**Created:** 2026-12-08

This document is required per project rulebook §19 (Documentation Requirements) because `orders` makes its own security-relevant decisions beyond the project's standard auth pattern: it owns money (order totals and the payment ledger), consumes stock under concurrency, and exposes sales data in a public form. Requested by ROADMAP.md §11.6.

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-12-08 | AI (Claude Opus 5.5) | Initial security documentation (ROADMAP.md §21 Phase 4) |

---

## §1 Access surfaces

Three gates, one per audience, declared as DRF permission classes (`core.permissions`):

| Surface | Gate | Authentication |
|---|---|---|
| Cart, checkout, `mine/*` | `IsCustomer` | `CustomerJWTAuthentication` only — a staff token is rejected with `wrong_token_kind` (customers `SECURITY.md` §1) |
| `admin/*`, `reports/*` | `IsStaff` | staff JWT only |
| `public/bestsellers/` | `AllowAny`, `authentication_classes = []` | none — a sent token is ignored, never refused |

`core/tests/test_access_gates.py` walks every routed view and fails if one is neither gated nor on the explicit public allowlist, so an ungated view cannot ship unnoticed.

## §2 Ownership is scoping, not checking

Every `mine/*` read and write resolves the order through a selector that filters on the caller (`get_own_order`, `get_own_order_by_number`). Another customer's order is therefore **not found** (the generic 404 `NOT_FOUND`), never "forbidden": a 403 would confirm that an order id or number exists. Order numbers are sequential and guessable by design (`MW-<year>-<n>`), which is safe only because of this rule — do not add a lookup that resolves an order before scoping it.

## §3 Money is server-derived

- Line prices, deal prices, coupon discounts and the order total are computed on the server at placement; the client never sends a price.
- `expected_total` (required) is the total the shopper was shown. It is compared, never trusted: a mismatch refuses placement with the live total in `details`, so a price that moved between view and click is re-confirmed rather than charged silently.
- `payment_status` is re-derived from the append-only payment ledger after every record, never set directly. A refund is a negative record; a linked reversal may not exceed what it reverses, and an unlinked refund may not exceed the net paid. A cancelled or returned order accepts refunds only.
- The delivery fee is staff-set and re-derives `payment_status` the same way.

## §4 Concurrency: one lock order

Placement takes its locks in a fixed order — customer → cart → coupon → variants (sorted by `variant_lock_key`) → order counter — and every other path that touches the same rows (account deletion, cancellation, returns, stock movements) takes a prefix of the same order. This is what prevents both double placement from a double click (the loser finds an empty cart: `ORDERS_CART_EMPTY`) and deadlocks between placement and cancellation. The order counter is locked last so the year's sequence is held for the shortest time. The PostgreSQL-only `tests/test_transaction_safety.py` guards these paths; SQLite cannot reproduce them.

## §5 Rate limits

- Checkout: its own per-customer scope (`orders_checkout`, 20/minute), because each call locks rows and consumes stock.
- Bestsellers: the shared anonymous `storefront_read` scope, plus `Cache-Control: public, max-age=60`.
- Staff and customer reads: the project default user rate.

## §6 Public sales data

`public/bestsellers/` returns product cards in rank order and **nothing else**: no unit counts, no revenue, no order data. Only published products appear, and cancelled or returned orders do not count. The figures themselves stay behind `IsStaff` in `reports/*`. Adding a count, a percentage or a "sold N" badge to the public payload discloses sales volume, so it is a product decision, not a refactor.
