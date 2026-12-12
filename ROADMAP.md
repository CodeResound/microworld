# Roadmap — Microworld V2

**Owner app:** `core`
**Version:** 1.16.3
**Status:** Active
**Created:** 2026-08-18

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.16.3 | 2026-12-12 | AI (Claude Opus 5.5) | §3.13 item 4 and §21.2 Phase 9 reversed (owner decision): `to_status` stays a `CharField` so release 1.0.0 carries no breaking change |
| 1.16.2 | 2026-12-09 | AI (Claude Opus 5.5) | §3.13 item 4 and §21.2 Phase 9 done: `to_status` is a choice list (breaking; on `dev`, unreleased) |
| 1.16.1 | 2026-12-09 | AI (Claude Opus 5.5) | §21.2: release `0.4.0` cut; Phase 8 done (PR #67) |
| 1.16.0 | 2026-12-09 | AI (Claude Opus 5.5) | Owner decisions of 2026-12-09: SMTP optional in staging and production; §3.13 item 3 done (fee changes off the timeline); §3.13 item 4 decided (`to_status` a ChoiceField after the v0.4.0 release, no payment cap); release v0.4.0 approved |
| 1.15.0 | 2026-12-09 | AI (Claude Opus 5.5) | §21.2: Phases 1–7 done (PRs #60–#66); Track 15 complete. §1.1: the superadmin backup trigger shipped (app `backups`) |
| 1.14.1 | 2026-12-08 | AI (Claude Opus 5.5) | §21.2: Phase 0 done (PR #57); release `0.3.0` cut |
| 1.14.0 | 2026-12-08 | AI (Claude Opus 5.5) | Housekeeping and the owner's WhatsApp-MVP decisions. §20.2: Phase 4 done (PR #56), track complete. New §21 (Track 15): sales over WhatsApp, so no payments, no cart or shopper accounts in the MVP storefront, no SMTP; 3-day returns; home hero, blog, FAQ and database backups to build; all listed tech debt to fix. §3.8–3.11 marked done (fixed in the 2026-09-27 audit, verified against the code); §3.12 partly; §1.1, §6, §9, §10, §11, §12, §14 statuses brought up to date |
| 1.13.4 | 2026-12-08 | AI (Claude Opus 5.5) | §20.2: Phase 3 done (PR #55), Phase 4 in progress |
| 1.13.3 | 2026-12-08 | AI (Claude Opus 5.5) | §20.2: Phase 2 done (PR #54), Phase 3 in progress. §20.1: `promotions` keeps an order's id and number, not a foreign key to `orders.Order` (as built in Phase 2) |
| 1.13.2 | 2026-12-08 | AI (Claude Opus 5.5) | §20.2: Phase 1 done (PR #53), Phase 2 in progress |
| 1.13.1 | 2026-12-08 | AI (Claude Opus 5.5) | §20.2: Phase 0 done (PR #52), Phase 1 in progress |
| 1.13.0 | 2026-12-08 | AI (Claude Opus 5.5) | §20 added: promotions and content, built from the storefront's PRO-1, PRO-2, CON-1 and CON-2 with the owner's decisions; the concepts rewritten and approved. §7 and §8 point to it; CON-3 deferred until the storefront sends its field lists |
| 1.12.0 | 2026-12-08 | AI (Claude Opus 5.5) | §19.3: Phase 2 done (PR #48); Phase 3 is release v0.2.0, the first release, which also upgraded Django, DRF and Pillow for known vulnerabilities. §19.4: read `main` at `v0.2.0` |
| 1.11.2 | 2026-12-08 | AI (Claude Opus 5.5) | §19.3: Phase 1 done (PR #47), Phase 2 in progress. §19.4: the shipped forms of INV-3, INV-5, INV-7, INV-9, INV-13 and ORD-5 |
| 1.11.1 | 2026-12-08 | AI (Claude Opus 5.5) | §19.3: Phase 0 done (PR #46), Phase 1 in progress |
| 1.11.0 | 2026-12-08 | AI (Claude Opus 5.5) | §19 added: the storefront's second request list (2026-12-01), triaged against `dev`, with the owner's decisions, the phase plan, the hand-back and the breaking changes the storefront has not seen |
| 1.10.0 | 2026-09-27 | AI (Claude Opus 5.5) | §18 complete: Phase 7 done (PRs #39, #40); §18.5 hand-back to the storefront |
| 1.9.7 | 2026-09-27 | AI (Claude Opus 5.5) | §18.4: Phase 6 done (PR #38), Phase 7 in progress |
| 1.9.6 | 2026-09-27 | AI (Claude Opus 5.5) | §18.4: Phase 5 done (PR #36, with the CI fix PR #37), Phase 6 in progress |
| 1.9.5 | 2026-09-27 | AI (Claude Opus 5.5) | §18.4: Phase 4 done (PR #35), Phase 5 in progress |
| 1.9.4 | 2026-09-27 | AI (Claude Opus 5.5) | §18.4: Phase 3 done (PR #34), Phase 4 in progress. §18.1: `available_quantity` on a cart line only when stock is short (owner, 2026-09-27) |
| 1.9.3 | 2026-09-26 | AI (Claude Opus 5.5) | §18.4: Phase 2 done (PR #33), Phase 3 in progress |
| 1.9.2 | 2026-09-26 | AI (Claude Opus 5.5) | §18.4: Phase 1 done (PR #32), Phase 2 in progress |
| 1.9.1 | 2026-09-26 | AI (Claude Opus 5.5) | §18.4: Phase 0 done (PR #31), Phase 1 in progress |
| 1.9.0 | 2026-09-26 | AI (Claude Opus 5.5) | §18 added: the storefront's request list of 2026-09-19, triaged item by item, with the owner's decisions and the phase plan. §3.13 items 1 and 2 moved to §18. Concepts revised: inventory, customers, company |
| 1.8.5 | 2026-09-26 | AI (Claude Opus 5.5) | §17.2: Phase 4 done (PR #26), Phase 5 in progress |
| 1.8.4 | 2026-09-26 | AI (Claude Opus 5.5) | §17.2: Phase 3 done (PR #25), Phase 4 in progress |
| 1.8.3 | 2026-09-26 | AI (Claude Opus 5.5) | §17.2: Phase 2 done (PR #24), Phase 3 in progress |
| 1.8.2 | 2026-09-26 | AI (Claude Opus 5.5) | §17.2: Phase 1 done (PR #23), Phase 2 in progress; §16.3 items 1.1 and 1.5 closed |
| 1.8.1 | 2026-09-26 | AI (Claude Opus 5.5) | §17.2: Phase 0 done (PR #22), Phase 1 in progress |
| 1.8.0 | 2026-09-26 | AI (Claude Opus 5.5) | §17 added: the email channel, account recovery and backup-codes track, with the owner's decisions and the phase plan. §5 points to it. Concepts revised: authenticate, customers, notifications, orders, project overview |
| 1.7.0 | 2026-09-26 | AI (Claude Opus 5.5) | §16 complete: all nine phases shipped (PRs #6–#16); only the §16.3 deferrals remain |
| 1.6.7 | 2026-09-26 | AI (Claude Opus 5.5) | §16.2: Phase 7 done (PR #15); Phase 8 in progress |
| 1.6.6 | 2026-09-26 | AI (Claude Opus 5.5) | §16.2: Phase 6 done (PR #14), Phase 7 in progress |
| 1.6.5 | 2026-09-26 | AI (Claude Opus 5.5) | §16.2: Phase 5 done (PR #13), Phase 6 in progress |
| 1.6.4 | 2026-09-26 | AI (Claude Opus 5.5) | §16.2: Phase 4 done (PR #11), Phase 5 in progress |
| 1.6.3 | 2026-09-26 | AI (Claude Opus 5.5) | §3.7 DONE (rebuild runs under the row lock). §16.2: Phase 3 done (PR #10), Phase 4 in progress |
| 1.6.2 | 2026-09-26 | AI (Claude Opus 5.5) | §16.2 status: Phase 2 done (PR #8), Phase 3 in progress |
| 1.6.1 | 2026-09-26 | AI (Claude Opus 5.5) | §16.2 status: Phase 1 done (PR #7), Phase 2 in progress |
| 1.6.0 | 2026-09-26 | AI (Claude Opus 5.5) | §16 added — the admin-portal (microworld-admin) request list of 2026-09-18, the owner's decisions on it, its nine-phase delivery order, and the items deferred out of it |
| 1.5.0 | 2026-09-14 | AI (Claude Opus 5) | §12 `grandway_ci` leftovers marked DONE — the CI job and `scripts/ci.sh` no longer name another project, and the long-standing CI failure was fixed in the same session |
| 1.0.0 | 2026-08-18 | AI (Claude) | Initial version — V1 audit findings plus the mudita.com.np parity scope agreed with the owner on 2026-08-18 |
| 1.1.0 | 2026-08-18 | AI (Claude Opus 5) | §3.1, §3.2 and §3.3 fixed and marked DONE; §1.1 records the owner's gateway selection |
| 1.2.0 | 2026-08-18 | AI (Claude Opus 5) | Owner elected to remove the `staff` tier: §3.4 superseded, §4 reduced to the duplicated-helper cleanup, three decisions added to §1.1 |
| 1.4.0 | 2026-08-18 | AI (Claude Opus 5) | Superadmin-only gate shipped for the 8 structural inventory deletes (`requires_superadmin` on the registry + `core.permissions.require_superadmin` + an enforcement test). §4 now closed except the duplicated-helper cleanup; the backup endpoint remains the one unbuilt piece of the authority model |
| 1.3.0 | 2026-08-18 | AI (Claude Opus 5) | `staff` tier removed — §3.4 RESOLVED. §1.1 records the superadmin-only endpoint set (admin CRUD, 8 structural inventory deletes, backup trigger) and that audit logs stay undeletable by everyone |

---

## 1. Why this document exists

V1 is complete: six apps, 130 registered endpoints, 551 tests, every endpoint policy-registered,
contract-documented and CI-gated. The commerce loop closes end to end — browse, cart, checkout,
stock consumption, status machine, delivery, return, payment facts.

Two things then changed the picture on 2026-08-18:

1. A structural audit of the commerce apps found defects that V1's test suite could not have
   caught, because the suite contained **no concurrency test for any commerce app**. §3 lists them;
   the three P0s marked DONE were fixed on 2026-08-18, together with the first such tests.
2. The owner set a new bar — feature parity with **`mudita.com.np`**, a Kathmandu tech store. That
   reverses four of the V1 non-goals recorded in `concepts/project_overview.txt` and introduces
   0% EMI, which V1 has no representation for at all.

This file is the backlog. It is deliberately **not** in `concepts/` — `CLAUDE.md` §36 states that
concept files are "a living draft, not a rulebook, and not a backlog", and this is precisely a
backlog. Concept files for the new apps live alongside the existing six and carry the product
thinking; this file carries sequence and priority.

**This document does not authorize any build.** Each track still passes the §25/§26 pre-coding
gates, and each new app additionally needs the `new-app` compatibility review and owner sign-off on
its concept file (§36).

### 1.1 Owner decisions of record (2026-08-18)

| Decision | Rulebook gate |
|---|---|
| ~~Payment-gateway integration approved **in direction**; specific gateways and libraries still require ratification before install~~ — superseded 2026-12-08: no online payments in the MVP (§21.1) | §28 item 10, then §24 |
| The `staff`-tier lockout (§3.4) is a live defect, to be fixed properly rather than documented away | §28 item 5 |
| All four parity areas — payments/EMI, promotions, content, service/RMA — rank high | §36 |
| ~~Gateways to integrate: **eSewa**, **Khalti**, and **Fonepay / ConnectIPS**~~ — superseded 2026-12-08 (§21.1) | §24 per library, before install |
| **The `staff` authority tier is removed.** `AuthorityType` becomes `superadmin` \| `admin`; each person keeps their own login and the user-management endpoints stay | §28 items 4, 5, 8 |
| Account provisioning collapses onto superadmin — with `staff` gone the one-tier-deep ladder leaves `admin → None`, so admins run the store but manage no accounts | §28 item 5 |
| `audit.ActorType.STAFF` is **retained**, marked historical-only — nothing writes it, but the append-only log stays able to decode it | §20 |
| ✅ **Shipped 2026-08-18** — Admin does everything except: admin-account CRUD, the 8 **structural** inventory deletes (department, category, brand, product_type, attribute, attribute_value, product, variant), and triggering a database backup. Image delete and related-product unlink stay with admin as routine upkeep | §28 item 5 |
| Audit logs stay **undeletable by everyone**, superadmin included — the log's value is that the most powerful account cannot edit it | §20 |
| ✅ **Shipped 2026-12-09** (§21 Phase 7, app `backups`) — the database backup is a **trigger-only** endpoint: the dump is written server-side and is never downloadable over HTTP, so one leaked superadmin token cannot exfiltrate every password hash in a single request | §28 items 10, 15 |

---

## 2. How to read the priority levels

**P0** — wrong behaviour reachable by a normal user today. Fix before building anything new.
**P1** — correctness or availability risk under concurrency or load, not yet observed in production.
**P2** — contract inconsistencies and papercuts; fold into whichever session touches the file.

Every reference in §3 was read at source and confirmed, not inferred from a summary.

---

## 3. Track 0 — Live defects

### 3.1 P0 — Double-checkout places two orders and consumes stock twice — **DONE 2026-08-18**

> Fixed on `fix_commerce_p0_defects_20260818_2003`. The cart is locked with `select_for_update()`
> for the whole placement and `CheckoutView` carries a scoped 20/minute throttle. Guarded by
> `orders/tests/test_transaction_safety.py` (PostgreSQL-only, verified to fail against the old code).
> See `orders/docs/DEBUG_HISTORY.md`. Original description retained below.

`orders/services.py:227-228` — `checkout()` reads `cart.items` with no lock. Two concurrent
`POST /api/v1/orders/checkout/` (a double-click, a client retry) both see the same items and both
run `_build_order`. There is no throttle and no idempotency key on `orders/views.py:132`.

**Fix:** `select_for_update()` on the `Cart` row as the first statement of `checkout()`; add a
scoped throttle; accept an optional idempotency key on the request.

### 3.2 P0 — The storefront price filter returns wrong products — **DONE 2026-08-18**

> Fixed on `fix_commerce_p0_defects_20260818_2003`. Price and availability now bind to one variant
> via a correlated `Exists()` subquery. Guarded by `inventory/tests/test_public.py::MultiVariantFilterTests`
> (2 of 4 verified to fail against the old code). See `inventory/docs/DEBUG_HISTORY.md`.

`inventory/selectors.py:182-187` — `price_min`, `price_max` and `in_stock_only` are three separate
`.filter()` calls on the multi-valued `variants` relation, so each opens its own SQL JOIN. A product
with a 50,000 variant and a 500,000 variant matches `?price_min=100000&price_max=200000`, and a
product can satisfy "in stock" on a different variant than the one that satisfied the price bound.

**Fix:** one combined `.filter(Q(...) & Q(...) & Q(...))`, or an `Exists()` subquery over active
variants. The existing test at `inventory/tests/test_public.py:68` uses single-variant products only
and structurally cannot catch this — the regression test must use a multi-variant product.

### 3.3 P0 — The customer brute-force limiter is defeatable — **DONE 2026-08-18**

> Fixed on `fix_commerce_p0_defects_20260818_2003`. The counter increments database-side with `F()`.
> Guarded by `customers/tests/test_transaction_safety.py` (PostgreSQL-only, verified to fail against
> the old code). See `customers/docs/DEBUG_HISTORY.md`.

`customers/services.py:222-229` — `customer.failed_login_count += 1` is a Python-side
read-modify-write with no lock, so N parallel wrong-password attempts increment the counter once.
`LOCKOUT_FAILURE_LIMIT` is 5 (`customers/constants.py:81`).

**Fix:** `F("failed_login_count") + 1` plus a `refresh_from_db` to evaluate the threshold. Preserve
the deliberate non-atomicity documented at `customers/services.py:210-212` — the increment must
survive the raise, so it must not move inside a transaction that the raise would roll back.

### 3.4 P0 — The `staff` authority tier can reach zero endpoints — **RESOLVED 2026-08-18**

> The owner elected to **remove the `staff` tier entirely** rather than fix its access, and it is
> now removed on `remove_staff_tier_20260818_2057`. `AuthorityType` is `superadmin | admin`,
> `is_staff` is unconditionally `True` and carries only its Django meaning, and nobody is locked
> out. Migration `authenticate/0006_remove_staff_authority_tier` promotes any surviving `staff`
> row to `admin` **and sets `is_staff=True` on it** — promoting the tier without the flag would
> have left the account holding `admin` on paper and still unable to reach an endpoint.
> Consequence accepted: all account provisioning now sits with superadmin.
> Original description below.

`authenticate/managers.py:56` sets `is_staff = authority_type != AuthorityType.STAFF`, while all 36
protected views gate on `is_staff`. The tier the store actually employs is the one tier locked out,
and the helper it fails against reports "Staff access required."

Two meanings of `is_staff` have collided: Django's ("may open the admin site") and this project's
interim §9 access gate. Both are load-bearing, so this is not a one-line fix — see §4.

### 3.5 P1 — Every checkout in the system serializes on one row — **DONE 2026-12-08**

> Placement now locks its variants first and allocates the order number last (§21 Phase 2; orders `DEBUG_HISTORY.md` 2026-12-08). Original description retained below.

`orders/services.py:164-165` calls `_allocate_order_number()` as the first argument to
`Order.objects.create()`. That takes `select_for_update()` on the `OrderCounter` row
(`orders/services.py:127`) and holds it until the enclosing transaction commits — after all stock
consumption, item creation, the status log and the activity row.

**Fix:** allocate the number last, or move to a PostgreSQL sequence.

### 3.6 P1 — Public facet computation is a request-amplification surface — **DONE 2026-12-08**

> Every attribute the request does not filter on is counted in one grouped query; only filtered attributes cost their own (§21 Phase 2; inventory `DEBUG_HISTORY.md` 2026-12-08). This unblocks INV-6, which is not scheduled. Original description retained below.

`inventory/selectors.py:271-293` issues one aggregate per filterable attribute inside a loop, and
re-executes the full filtered listing subquery for the brand facet, the price bounds, and each
attribute iteration. On a category with 12 filterable attributes that is 14+ executions of the
listing query per request, on an unauthenticated endpoint throttled at 120/min/IP.

**Fix:** a single grouped aggregate over the attribute-value join.

### 3.7 P1 — `rebuild_stock_cache` can corrupt the value it repairs — **DONE 2026-09-26**

> Fixed alongside `StockMovement.balance_after` (§16, Phase 4): each variant is repaired under the
> `select_for_update` row lock `record_stock_movement` takes. Guarded by
> `inventory/tests/test_transaction_safety.py` (PostgreSQL-only; fails against the old code). See
> `inventory/docs/DEBUG_HISTORY.md`. Original description retained below.

`inventory/services.py:624-627` — one aggregate then one update per variant, with no lock. A
concurrent `record_stock_movement` landing between them is silently overwritten by the repair tool.

**Fix:** a single `annotate(Subquery(...)).update(...)`, or take the same row lock
`record_stock_movement` takes at `inventory/services.py:566`.

### 3.8 P1 — The company "singleton" is not a singleton — **DONE 2026-09-27**

> Fixed in the 2026-09-27 code audit: a `singleton_key` unique constraint and `get_or_create` (`company/services.py`). Verified against the code 2026-12-08. Original description retained below.

`company/models.py:13` has no unique constraint and no `Meta.ordering`; `company/services.py:36` is
`Company.objects.first()` on an unordered queryset. Two concurrent first-time `PATCH`es both take
the `None` branch and create two rows, after which the public profile served at
`company/selectors.py:20` is non-deterministic.

**Fix:** a check constraint pinning a fixed pk, or `get_or_create(pk=<fixed>)`, plus `Meta.ordering`.

### 3.9 P1 — `delete_draft_product` deletes image files before the database delete — **DONE 2026-09-27**

> Fixed in the 2026-09-27 code audit: every image-file purge now waits for the commit (`_purge_image_files_on_commit`). Verified 2026-12-08. Original description retained below.

`inventory/services.py:297-313` removes files from disk at lines 310-311, then calls
`product.delete()` at line 312 with no enclosing transaction. A `ProtectedError` leaves the files
irrecoverably gone and the product still present.

**Fix:** `atomic()`, and delete files on commit rather than before.

### 3.10 P1 — Audit records the proxy IP for every shopper — **DONE 2026-09-27**

> `customers/views.py` uses `core.network.client_ip`. Verified 2026-12-08. Original description retained below.

`customers/views.py:86-90` reads `request.META["REMOTE_ADDR"]` directly. `core/network.py:16` exists
specifically because that records the proxy rather than the client on audit surfaces — its docstring
cites the 2026-08-17 finding — and `authenticate/views.py:67` uses it correctly. The customer session
table therefore records the wrong IP behind a load balancer while the staff session table records
the right one.

**Fix:** one line; call `core.network.client_ip`.

### 3.11 P1 — Check-then-create races surface as 500s — **DONE 2026-09-27**

> Fixed in the 2026-09-27 code audit: each listed path catches `IntegrityError` into its domain error, and addresses are created under the customer's row lock. Verified 2026-12-08. Original description retained below.

Concurrent duplicates reach a database unique constraint that nothing catches, so the loser gets an
unhandled `IntegrityError` instead of the app's domain error:

| Path | Constraint |
|---|---|
| `customers/services.py:107` `register_customer` | `Customer.email` unique |
| `customers/services.py:382` `add_to_wishlist` | `uniq_wishlist_pair` |
| `customers/services.py:405` `submit_review` | `uniq_review_per_customer_product` |
| `customers/services.py:341` `create_address` | address cap bypassable; default-flag partial uniques |
| `inventory/services.py:371` first-variant default | `uniq_default_variant_per_product` |
| `inventory/services.py:528` `link_related` | `uniq_related_pair` |

**Fix:** catch `IntegrityError` and re-raise as the owning app's domain error. Separately, wrap the
multi-table service functions that currently write without one in `atomic()` —
`inventory/services.py` (taxonomy create/update/delete, `delete_category`, `delete_variant`,
`link_related`/`unlink_related`), `orders/services.py:107-115`, `customers/services.py:369,429`,
`company/services.py:34-39`.

### 3.12 P1 — Missing indexes on fields filtered at scale — **DONE 2026-12-08**

> `Order.payment_status` is indexed (`idx_order_payment_time`, 2026-09-27). §21 Phase 2 added `idx_product_status_published` (inventory `0007`) and trigram GIN indexes on `Customer.email` and `phone` (customers `0008`).

| Field | Query site | Status |
|---|---|---|
| `Product.published_at` | `inventory/selectors.py:205` — the default sort for **every** storefront page | no index |
| `Order.payment_status` | `orders/selectors.py:63-64` | no index (only `(status, created_at)` and `(customer, created_at)`) |
| `Customer.email`, `Customer.phone` | `customers/selectors.py:152`, `orders/selectors.py:67` — `icontains` | only `name` has a trigram GIN; a unique btree cannot serve `icontains` |

### 3.13 P2 — Contract inconsistencies

1. `?ordering=price_asc` sorts by `Min(variants__price)` (`inventory/selectors.py:149`) but the card
   renders the **default** variant's price (`inventory/serializers.py:534`) — a multi-variant list is
   visibly not in price order. **DONE 2026-09-26** (§18 Phase 2, storefront 2.2): cards gain
   `price_min` / `price_max`, the same figures the sort uses.
2. An empty cart returns `"total": "0"` where every non-empty cart returns a 2-decimal string
   (`orders/views.py:82`). **DONE 2026-09-26** (§18 Phase 1, PR #32: `"0.00"`).
3. `set_delivery_fee` writes an `OrderStatusLog` row with `from_status == to_status`
   (`orders/services.py:369`). A fee change is not a transition and should not appear in the
   customer-facing timeline. **DONE 2026-12-09** (owner decision: keep it off the timeline): the row
   is no longer written; the audit event carries the old and new fee and the note.
4. `to_status` is a bare `CharField` (`orders/serializers.py:239`) where every other status parameter
   in the project is a `ChoiceField`; `PaymentCreateSerializer.amount` has no upper bound
   (`orders/serializers.py:255`), so a mistyped figure is accepted. **DONE 2026-12-09** (after `v0.4.0`):
   `to_status` is a `ChoiceField`; no payment cap (the owner gave no figure). Decision text: The `to_status` change turns an
   unknown status from `ORDERS_ORDER_TRANSITION_INVALID` into `VALIDATION_ERROR`, a changed error
   code (§29, a MAJOR under `CLAUDE.md` §41.1), so it lands on `dev` after the `v0.4.0` release, in its
   own pull request. **REVERSED 2026-12-12** (owner decision, before release `1.0.0`): no breaking
   change ships, so `to_status` is a `CharField` again and an unknown value answers
   `ORDERS_ORDER_TRANSITION_INVALID`, as in `v0.4.0`; the status machine's whitelist is the check.
5. `edit_review` takes a `customer` argument it never references (`customers/services.py:416`) —
   it reads as ownership enforcement that is not there. Either assert it or drop it. **DONE
   2026-12-08** (§21 Phase 4): dropped. Ownership is the view's scoped `get_own_review` lookup.
6. `reset_dev_data`'s docstring claims no `PROTECT` relationships exist outside `policy_engine`
   (`core/management/commands/reset_dev_data.py:34`). There are 16, so the command raises
   `ProtectedError` partway and leaves the database half-wiped. The same docstring references an
   `organization` app that does not exist in this repository — text carried over from the template.
   **DONE 2026-12-08** (§21 Phase 4): the docstring was corrected on 2026-09-27; the command now
   deletes in passes inside one transaction, so it clears a populated database or rolls back whole
   (`core/docs/DEBUG_HISTORY.md` 2026-12-08).
7. Duplicate registration returns a **case-dependent** error code: DRF's `UniqueValidator` runs on the
   raw value before `validate_email` lowercases it (`customers/serializers.py:46-59`), so a
   differently-cased duplicate yields `CUSTOMERS_EMAIL_TAKEN` and a same-cased one yields
   `VALIDATION_ERROR`. **Resolved earlier** (re-checked 2026-12-08): registration no longer reveals a
   taken address at all (customers `SECURITY.md` §2, 2026-09-26). The email field is declared
   without a uniqueness validator, so case cannot change the answer.
8. `core/settings/base.py:129` cites a guard test `core/tests/test_throttle_backend.py`; the file is
   `core/tests/test_production_throttle_cache.py`. **DONE 2026-12-08** (§21 Phase 4).

---

## 4. Track 1 — Authorization

One Django boolean currently guards `GET /api/v1/inventory/departments/` and
`POST /api/v1/orders/admin/<id>/payments/` alike. Admin and superadmin are indistinguishable at all
36 gated endpoints, and `staff` reaches none of them (§3.4). The policy engine already records
`permission_key`, `risk_level` and dependency edges for all 130 endpoints — the metadata exists and
nothing consults it.

**Substantially reduced 2026-08-18.** Removing the `staff` tier (§3.4) takes items 1–3 off the table:
a two-tier system with an inline ladder does not need a role/grant engine, and there is no longer a
locked-out tier to unlock. What survives is item 4, which is a genuine defect independent of tiers.
Items 1–3 are retained below as the design to revisit only if per-endpoint authority is ever wanted.

1. ~~Build the `permissions` app that `CLAUDE.md` §9 describes as existing but which is **not present
   in this repository**: `PermissionRole` / `PermissionRolePermission` / `PermissionRoleBinding` /
   `PermissionGrant` / `PermissionDeny`, and `check_permission()` / `explain_permission()` enforcing
   each target key's strict `requires` dependencies at grant time.~~ (deferred — see above)
2. ~~Add a `RequiresPermission` DRF permission class; each view declares its `permission_key`.~~ (deferred)
3. ~~Redefine access: `is_staff` reverts to meaning *Django-admin access only*.~~ (achieved by §3.4's removal instead)
4. **DONE 2026-12-08 (§21 Phase 3).** `core.permissions.IsStaff` / `IsCustomer` are declared on every staff and customer view; `core/tests/test_access_gates.py` fails on any routed view that is public or merely signed-in without being listed. Original text: replace the six byte-identical `_require_staff` copies (`inventory/views.py:67`,
   `customers/views.py:67`, `orders/views.py:51`, `company/views.py:27`, `audit/views.py:30`,
   `core/policy_engine/views.py:30`) and the two `_require_customer` copies (`customers/views.py:61`,
   `orders/views.py:45`) with `IsStaff` / `IsCustomer` classes.

Item 4 carries its own risk worth stating: the customer surface sets `permission_classes =
[AllowAny]` across roughly 30 handlers and depends on each one remembering a manual gate call as its
first statement. A handler that forgets the line is a silently public endpoint, and no test would
fail.

**Gate:** §28 item 5. This needs its own session and explicit approval before any view changes.

---

## 5. Track 2 — Notifications

> **2026-09-26: decided and scheduled as §17.** The owner chose a database outbox plus a worker
> command instead of Celery (no Redis, no new package), which answers this track's §28 item 15 question
> without adding infrastructure. The text below is retained as the original framing.

There is no `EMAIL_BACKEND`, no `send_mail`, no SMS channel and no queue anywhere in the project.
That single absence cascades into six documented gaps: no order confirmation, no shipment notice, no
email verification, **no password reset for customers or staff**, no return status updates, and no
payment receipts. `customers/docs/INTEGRATION.md` §9 states the consequence plainly — the
forgot-password screen cannot be built against the current API.

A `notifications` app: a template registry, channel adapters (SMTP first, SMS later), an append-only
delivery log carrying provenance, idempotency keys, and retry behaviour.

Per §1 this crosses the Celery threshold on all three counts — external I/O, retry required, outside
the request cycle — so this track also introduces the project's first background worker. That in turn
unblocks the scheduled work the system currently cannot run at all, including the existing
`customers/management/commands/prune_activity_events.py`, which has nothing invoking it.

**Gates:** §28 item 15 (adding a queue/worker), §28 item 9 (environment configuration for SMTP),
§24 for every new dependency.

**Sequencing note:** the leaked SMTP password recorded in `LEGACY_ANALYSIS.md` §1 is still
unrotated in GitHub history. Rotate before this track introduces live SMTP credentials, not after.

---

## 6. Track 3 — Payments & EMI

> **2026-12-08: dropped for the MVP (§21.1).** The owner sells over WhatsApp; there is no online payment integration. The text below is retained as the original framing.

`mudita.com.np`'s headline is 0% EMI on selected ASUS and Dell laptops, with a dedicated landing page
and a category filter. Microworld has no customer payment path at all: `PaymentRecord` is a
staff-entered fact with methods `cash | bank_transfer | cod | other`, created only through
`POST /api/v1/orders/admin/<id>/payments/`.

A new `payments` app:

- **Gateway boundary.** One client class per provider under `payments/integrations/`, never called
  from a view, serializer or model (§16). Candidates for §24 review: **eSewa**, **Khalti**,
  **Fonepay** (QR and interbank), **ConnectIPS** (real-time bank transfer), and card. Nothing is
  installed until that review lands.
- **Payment intents** with idempotency keys, and a **webhook surface** with signature verification
  and replay protection. §15 requires the idempotency rule, retry behaviour and failure behaviour to
  be documented before implementation.
- **Reconciliation** against the existing `PaymentRecord`, which stays as the audit-side fact table.
  It is not replaced — the gateway records what a processor said, `PaymentRecord` records what the
  store recognises, and those are different facts.
- **COD with prepayment.** Mudita requires NPR 2,000 prepaid before a COD dispatch. Model this as a
  configurable rule, not a constant.
- **EMI.** `EmiPlan` (bank or partner, tenure in months, interest rate, zero-interest flag, the
  eligible product/variant/brand set, minimum cart value) and `EmiApplication` against an order. It
  surfaces as a storefront filter and a product-detail "from NPR X/month" line — that visibility is
  the reason the parity matters commercially.

**Depends on:** Track 2 (receipts and failure notices), Track 1 (who may issue a refund).
**Gates:** §28 items 10 and 4, §21 if any new store is proposed, §24 per library.

---

## 7. Track 4 — Promotions & deals

Mudita runs a weekly-offer page. Microworld has only `ProductVariant.compare_at_price` — a static
strike-through with no schedule and no campaign. There is no occurrence of coupon, voucher or
promotion anywhere in the codebase.

A new `promotions` app: `Campaign` (time-boxed, NPT-aware start and end per §39.5), `CampaignRule`
(percent / fixed / bundle, scoped to product, variant, category or brand), `Coupon` (code, usage caps
both global and per-customer, minimum cart value, stacking policy) and `CouponRedemption`
(append-only). Checkout gains a validated discount step, and `Order` gains a `discount_amount` plus a
snapshot of what was applied — consistent with how it already snapshots prices and addresses.

`compare_at_price` is deliberately left alone. It remains the manually-entered "was/now" price, and
campaign pricing is derived on top of it. Two mechanisms is the correct answer here; collapsing them
would lose the distinction between a permanent price position and a scheduled offer.

`concepts/inventory.txt` anticipated this: "no scheduled campaign/coupon engine in V1 … a promotions
module would be its own app later."

**2026-12-08: being built, narrower than above.** See §20: hand-picked deal prices rather than rules,
coupons that skip deal items, no bundles.

---

## 8. Track 5 — Content & CMS

Mudita publishes a blog and five policy pages that a storefront needs both practically and legally:
`shipping-information`, `return-policy`, `warranty-policy`, `terms-and-conditions` and an about page.
Microworld's `company` app is a profile and business hours, and `concepts/company.txt` explicitly
drafts CMS out of V1.

A new `content` app: `Page` (slug, title, body, SEO meta, published state), `Post` and `PostCategory`
(the blog), `Banner` (homepage slider with schedule and placement), `FaqItem`,
`NewsletterSubscriber`, and `ContactMessage` — which answers the "public contact-us inbox" open
question left in `concepts/company.txt`.

Grouped into this track because it is the same consumer surface: **`sitemap.xml`**, an RSS feed, and
SEO metadata on `Category` and `Brand`. Only `Product` carries `meta_title` and `meta_description`
today (`inventory/models.py:174-175`).

**2026-12-08: being built, narrower than above.** See §20: policy pages and curated collections. The
contact inbox was declined (§17.1); the blog, FAQ, newsletter list, banners and sitemap are not in the
first cut.

---

## 9. Track 6 — Service, RMA & warranty

> **2026-12-08: replaced for the MVP by a 3-day return rule (§21.1).** No `service` app. The text below is retained as the original framing.

Mudita runs a repair counter and publishes a 5-day DOA window. Microworld's return path is
order-level only — `return_requested → returned`, all items at once, with no window rule, no per-item
granularity, no RMA record, and no connection to the `warranty_months` already on
`inventory.Product` (`inventory/models.py:168`).

A new `service` app:

- `ReturnRequest` and `ReturnItem` — per-item, distinguishing DOA from warranty, with an eligibility
  window computed from `Order.delivered_at`.
- `WarrantyClaim` — anchored to the order item's serial and `Product.warranty_months`.
- `ServiceJob` — intake → diagnosis → repair → ready → collected, with its own enforced status
  machine mirroring the one in `orders/constants.py`.

`orders`' existing `return_requested` and `returned` statuses remain the order-level summary; the
service app owns the detail. Refunds route through Track 3. This needs a documented cross-app
boundary in both apps' `DATA_CONTRACT.md` and in `service`'s `INTEGRATION.md` §2 `Requires` (§4).

---

## 10. Track 7 — Parity gaps inside the existing apps

> **Status 2026-12-08.** Done: order lookup by number (§19, ORD-5), date and fiscal-year filters (§16, §19), `billing_address` (§17 Phase 4), `staff_note` writes (§16), image derivatives (§18 Phase 7), sales analytics (§16), account deletion (§17 Phase 3), numeric ranges (below). Declined: invoices (§17.1), delivery methods (§21.1). Product compare is built in the storefront, with no backend work (§21.1).

No new app required; high storefront visibility.

- **Product compare.** Mudita carries it in the main navigation. Microworld has a wishlist but no
  compare. `ProductSpecification` already has the group/label/value shape an aligned comparison needs.
- ~~**Numeric attribute range filters.**~~ **DONE 2026-09-26** in §17 Phase 7: the public listing
  accepts `?attr.<code>_min=` / `?attr.<code>_max=` on integer and decimal attributes, so "16 GB or
  more, under 150k, in stock" is one request.
- **Delivery methods.** Mudita offers free 2-day delivery *and* store pickup, with a tracking number
  on dispatch. Microworld has a flat staff-entered `delivery_fee`, no method, no zones, no tracking
  field.
- **Order lookup by `order_number`.** The customer receives `MW-2026-000042` and cannot search by it.
- **Date-range and fiscal-year filters on order lists.** Absent, despite
  `core.nepal.calendar.fiscal_year_gregorian_range()` existing for exactly this (§39.4).
- **`billing_address` is never captured** — the column exists and is always null.
- **`staff_note` has no write path** — the field serializes but only Django admin can set it.
- **Invoice and receipt rendering.** `vat_amount` is a JSON line; nothing produces a document.
- **Image derivatives.** The storefront is served originals up to 5 MB through a Django worker.
- **Sales and analytics.** No revenue-by-period, no best-sellers, no admin dashboard aggregate.
- **Account deletion / erasure path.** Named as undesigned in `customers/docs/INTEGRATION.md` §9.

---

## 11. Track 8 — Engineering hygiene

> **Re-checked item by item 2026-12-08 (§21 Phase 4).** The original text below is kept as the record; the outcome of each item is here.
>
> | Item | Outcome |
> |---|---|
> | §11.1 `_require_staff` / `_require_customer` | Done in §21 Phase 3: `core.permissions.IsStaff` / `IsCustomer` |
> | §11.1 `_normalize` helpers, `NormalizedTextMixin` | Done: one `normalize_unicode` (empty values pass through) and one `NormalizedTextMixin`, both in `core.nepal.text`; the per-app copies are gone |
> | §11.1 `validate_image_upload` and the image limits | Done: moved to `core.media` (`validate_image_upload`, `sanitized_image_upload`, the size, format and pixel limits). `company` and `content` import them from `core`, so `company` no longer depends on `inventory` |
> | §11.1 `_domain_error` (5) and the audit-emitter wrappers (6) | **Kept, deliberately.** Each maps its own app's exception or audit vocabulary onto the shared helper (`core.responses.error_response`, `audit.services.record_event`) in a few lines; one shared version would need every app's error types or a registry, which is more coupling than the repetition costs |
> | §11.2 `core/querying.py` | Resolved earlier: `parse_date_window` is used by audit, inventory, notifications and orders |
> | §11.2 `core/validators.py` | Done: `validate_fiscal_year_label` is used (through `parse_date_window`). The unused `validate_contact_number` and `validate_currency_code` were removed rather than wired: wiring the phone rule would tighten validation on five apps' phone fields, a contract change nobody has asked for. Phone validation stays an open product question |
> | §11.3 `models.py` imports | Done: every remaining cross-app model import is for type annotations only, under `TYPE_CHECKING`. `customers` importing inventory's `ProductCardSerializer` is **kept, deliberately**: the wishlist and recently-viewed cards are meant to be the catalogue's card, and the dependency is recorded in customers `INTEGRATION.md` §2 |
> | §11.4 | Resolved 2026-09-26 (below) |
> | §11.5 tests | The named untested paths all have tests; the last, `unlink_related`, was added in this phase. The concurrency defects §3.5, §3.7, §3.8 and §3.11 have PostgreSQL-only tests in each app's `test_transaction_safety.py` |
> | §11.6 enum literals | Done: the remaining literals in `core/policy_engine/selectors.py` use `DependencyDirection` and `RiskLevel`; the others were fixed earlier |
> | §11.6 listing parameters in the view | Done: `parse_public_listing_params` and its helpers moved to `inventory/serializers.py`. The cart total uses `cart_payload` (fixed earlier) |
> | §11.6 ordering vocabulary defined twice | Done: `PUBLIC_ORDERINGS` is the one list; the selector raises on an ordering it does not implement instead of falling back, and a test walks every accepted value |
> | §11.6 `get_duplicate_permission_keys()` | **Kept, deliberately**: it is one of `validate_policy_engine`'s rules and guards the registry should a migration ever relax the unique constraint; it costs one grouped query |
> | §11.6 throttling | Resolved earlier: staff password change has `auth_password_check`, checkout `orders_checkout`, media `storefront_media`. Staff endpoints use the default user rate, accepted for a small known staff |
> | §11.6 documentation debt | Done: `DEBUG_HISTORY.md` exists for `audit`, `customers` and `inventory`; `orders/docs/SECURITY.md` written in this phase |

### 11.1 Duplication to consolidate into `core/`

| Duplicated | Copies |
|---|---|
| `_require_staff` | 6 (see §4 item 4) |
| `_require_customer` | 2 |
| `_normalize` helper | 6 sites across four apps |
| `NormalizedTextMixin` | 2 identical class definitions (`inventory/serializers.py:57`, `customers/serializers.py:25`) |
| `_domain_error` | 4 near-copies |
| Audit-emitter wrapper | 4 near-copies |
| `validate_image_upload` + `IMAGE_MAX_BYTES` / `LOGO_MAX_BYTES` | used by two apps, owned by one |

The last one inverts a dependency: `company/serializers.py:9-10` imports `inventory`'s validator and
constants, so `company` cannot function without `inventory`. §2's "shared utilities used by 2+ apps"
rule exists precisely for this case, and `core/` is where it belongs.

### 11.2 Dead code asserting dependencies that do not exist

- `core/querying.py` — 120 lines, zero call sites. `narrow_to_window` is never called; `resolve_window`
  is called only from within the same file. Its docstring justifies its place in `core/` by claiming
  it is needed identically in seven apps and prevents duplication across seven `selectors.py` files.
  Neither is true today.
- `core/validators.py` — all three exports unused. `validate_contact_number` sits idle while
  `Customer.phone`, `Address.phone` and both `Company` phone fields are bare `CharField`s with no
  validation at all; `validate_fiscal_year_label` sits idle while `audit/views.py:27` and
  `audit/selectors.py:61-63` re-implement fiscal-year resolution inline — the exact duplication that
  module's own docstring says it exists to prevent.

Either delete both, or wire them to the call sites their docstrings claim. Leaving them as-is is the
worse option: they are load-bearing in documentation and inert in fact.

### 11.3 Cross-app coupling to correct (§4)

Six `models.py` imports that are not ForeignKey references — `orders/services.py:18,25`,
`orders/selectors.py:7`, `orders/views.py:14`, `customers/services.py:23`, and
`customers/selectors.py:8`, the last of which builds a queryset directly against `inventory`'s table.
Additionally `customers/serializers.py:14` imports `inventory`'s `ProductCardSerializer`, so a change
to inventory's card shape silently changes the wishlist and recently-viewed payloads.

### 11.4 App-specific logic in `core/`

`core/management/commands/seed_demo_data.py` is 241 lines importing `authenticate`, `company`,
`customers` and `inventory`. That is commerce seeding living in `core/`, which §2 forbids. Both
`inventory/management/commands/` and `customers/management/commands/` already exist; the orchestrator
can stay in `core/` as a thin command that calls per-app ones.

**Resolved 2026-09-26** (`chore/expand_demo_seed_20260926_1243`): each app now seeds its own rows from
its own `seed_demo_*` command (`authenticate`, `company`, `inventory`, `customers`, `orders`), and
`core`'s `seed_demo_data` only fixes their order. What remains in `core/` is `core/demo_seed.py` — the
development guard, the demo-identity markers, and the Pillow image renderer — a shared utility used by
five apps, which §2 allows.

### 11.5 Tests

551 methods, but the distribution is inverted against risk:

| App | Tests | Endpoints |
|---|---|---|
| `core/policy_engine` | 230 | 7 |
| `authenticate` | 101 | 21 |
| `inventory` | 73 | 51 |
| `core` | 40 | 2 (health/ready) |
| `customers` | 37 | 28 |
| `audit` | 30 | 3 |
| `orders` | 30 | 15 |
| `company` | 10 | 5 |

`orders` owns checkout, money and the status machine and has 30 tests. As of 2026-08-18 the first commerce concurrency tests exist —
`orders/tests/test_transaction_safety.py` and `customers/tests/test_transaction_safety.py`, covering
§3.1 and §3.3. The remaining concurrency defects (§3.5, §3.7, §3.8, §3.11) are still untested. `authenticate/tests/test_transaction_safety.py` is the
model to copy, and the `test-postgres` CI job added on 2026-08-18 is already in place to run them —
SQLite cannot reproduce `SELECT … FOR UPDATE`.

Named untested paths: `update_image` and image primary-replacement, `unlink_related`,
`BrandListPublicView`, `BrandLogoFileView`, variant coordinate replacement, the empty-cart response
shape, payment re-derivation after a delivery-fee change, refund behaviour on a non-closed order,
`LogoutView`, `delete_review`, `CompanyMediaView` with an unknown field, and `is_open_now()` with
hours unset.

### 11.6 Smaller items

- Enum values re-hardcoded as string literals in five places: `orders/serializers.py:66`,
  `inventory/serializers.py:280`, `inventory/views.py:399`, `core/policy_engine/selectors.py:140`
  (and four sibling lines), `core/policy_engine/selectors.py:248`.
- Business logic in views (§6): `inventory/views.py:574-622` `_parse_public_filters` is 49 lines of
  parsing, coercion, validation and a database query that belongs in a serializer; cart total
  arithmetic at `orders/views.py:82` duplicates `orders/services.py:160-162`.
- The public-listing ordering vocabulary is defined twice — `inventory/views.py:601` and
  `inventory/selectors.py:204-210`. Adding a sort option to one and not the other either 400s or
  silently falls back.
- `core/policy_engine/selectors.py:258-266` `get_duplicate_permission_keys()` groups by a column
  declared `unique=True` (`core/policy_engine/models.py:95`) and can never return a non-empty list.
- **Throttling gaps:** no scoped throttle on any of the 36 staff endpoints; none on
  `PasswordChangeView`, which verifies the current password with no failure counter (1000
  guesses/hour against a valid session); none on `CheckoutView`; and the media-streaming endpoints
  permit roughly 600 MB/min/IP of blocking I/O through the application process.
- **Documentation debt:** `DEBUG_HISTORY.md` missing for `audit`, `customers` and `inventory`;
  `SECURITY.md` missing for `orders`, the app that owns money and the status machine.

---

## 12. Track 9 — Operations

> **Status 2026-12-08.** `deploy.md` and `deploy/` (systemd units and timers, nginx sample, env template) exist since §17 Phase 8, and v0.2.0 shipped with them; the email outbox worker and the scheduled jobs run as systemd timers, not Celery. The leaked AWS keys and SMTP password exist only in the **legacy** code's git history (`microcentral/`); the new code uses neither. Rotating them is an owner action at AWS and the mail host, not a code change. A first deployment to a real host has not been run.

- **No Dockerfile, no compose file, no deploy script.** `gunicorn` is the entire production runtime
  dependency. A compose stack (app + PostgreSQL 16 + Redis) would also resolve the fact that
  `core/settings/production.py:40` *requires* a shared cache backend that nothing in `requirements/`
  provides.
- **No error tracking, no metrics, no structured JSON logging** — plain text to console and a
  rotating file.
- **No background worker or scheduler**, which is why `prune_activity_events` has nothing invoking it
  and why an auto-cancel window for stale unpaid orders cannot be built. Track 2 introduces this.
- ~~**`grandway_ci` leftovers** in the `policy-engine` job of `.github/workflows/ci.yml`.~~
  **DONE 2026-09-14.** The job's database, user and password are now `ci_db`/`ci`/`ci`, and
  `scripts/ci.sh`'s header no longer names another project. Fixed while initializing the re-pasted
  `.claude/`+`.github/` governance (`chore/initialize_git_cycle_20260914_1212`, PR #3). That same
  session also found and fixed the reason CI had never once been green on this repository: §10 keeps
  every `.env` out of git, but `core/settings/development.py` opened `.env.development`
  unconditionally and `test_settings_selection.py` asserted a repo-root `.env` fallback that cannot
  exist in CI. See `core/docs/DEBUG_HISTORY.md` (2026-09-14).
- **Unrotated leaked credentials.** AWS keys and an SMTP password remain in GitHub history on `main`
  per `LEGACY_ANALYSIS.md` §1. See §5's sequencing note.

---

## 13. Sequencing

```
Track 0 (defects)   ──┐
Track 1 (authz)     ──┼──→ Track 2 (notifications + worker) ──┬──→ Track 3 (payments/EMI)
                      │                                       └──→ Track 6 (service/RMA)
                      └──→ Track 4 (promotions)
                           Track 5 (content/CMS) — independent, may run in parallel
Track 7 / 8 / 9 — continuous; fold into whichever session touches the app
```

Track 0 and the credential rotation in §12 have no prerequisite and should start first.
Track 2 gates Tracks 3 and 6.

Track 1 should land before Tracks 3–6 so the new apps are built against real permission enforcement
rather than retrofitted. Retrofitting authorization across four more apps is how the existing six
ended up with six copies of the same helper.

---

## 14. Parity scorecard — `mudita.com.np`

| Capability | Microworld today | Track |
|---|---|---|
| Catalogue, brands, categories, specs, gallery | **Built** — stronger: typed attributes, SKU variants, stock ledger | — |
| Search, autocomplete, facets | **Built** — pg_trgm, numeric range filters | — |
| Accounts, wishlist, cart, orders | **Built** | — |
| Reviews and ratings | **Built** — moderated | — |
| Store profile, hours, location | **Built** | — |
| Compare products | Storefront-only (no backend needed, §21.1) | §10 |
| 0% EMI / installments | Not in the MVP — sales over WhatsApp (§21.1) | §6 |
| eSewa / Khalti / Fonepay / ConnectIPS / card | Not in the MVP — payment is arranged on WhatsApp (§21.1) | §6 |
| COD with NPR 2,000 prepayment | Not in the MVP — arranged on WhatsApp (§21.1) | §6 |
| Weekly deals, coupons, bundles | **Built** — campaigns with deal prices and coupons (§20); no bundles. Coupons stay dormant while there is no cart | §7, §20 |
| Free 2-day delivery, store pickup, tracking number | Declined for now — flat staff-set fee (§21.1) | §10 |
| 5-day DOA, RMA, warranty claims, repair jobs | A 3-day whole-order return rule (§21.1); no RMA or repair jobs | §9 |
| Blog, policy pages, FAQ, banners, newsletter | Policy pages built (§20); blog and FAQ planned (§21); banners are the storefront's; newsletter audience and unsubscribe built (§17), sending needs SMTP | §8, §21 |
| `sitemap.xml`, RSS, category and brand SEO meta | Category and brand SEO meta built (§18, PR #39); sitemap is the storefront's (§21.1) | §8 |
| Order confirmation email, password reset | **Built** (§17), but nothing sends without SMTP, which the MVP does not configure (§21.1) | §5, §17 |

The comparison was assembled from search results and the site's URL structure; `mudita.com.np`
returns HTTP 403 to automated fetches, so the inventory above is not a page-by-page audit. Confirm
the payment-method list and the exact EMI partner terms with the owner before Track 3 is specified.

---

## 15. What this document does not do

It does not authorize a build. Each new app in §6–§9 requires, in order: an owner-reviewed
`concepts/<app_name>.txt` (§36), the `new-app` compatibility review, the §25 pre-coding gates, and
the §28 approvals named in each track. Each track in §3 and §10–§12 requires the §25/§26 gates
appropriate to its scope classification.

---

## 16. Track 10 — Admin-portal requests (2026-09-18)

The admin portal (`microworld-admin`) sent 40 requests for things the API does not cover yet. The
list came as `new_additions.md`, which the frontend team owns and which is not committed here. Each
item was checked against the code on 2026-09-26. Item numbers below are theirs.

### 16.1 Owner decisions (2026-09-26)

| Decision | Rulebook gate |
|---|---|
| **Revenue** = `Σ OrderItem.line_total` (VAT-inclusive, no delivery fee) over orders not cancelled or returned, bucketed by the NPT day the order was placed. **Units** = `Σ quantity` under the same rule. Used by every report | §32 (no invented business rules) |
| All sales-derived figures are served by `orders` report endpoints. Inventory and customers rows do not carry them, so no reverse app dependency is created | §4 |
| Walk-in sales: `Order.customer` becomes nullable, and may be null only when `channel = walk_in` | §20 |
| `requires_superadmin` is set on the 11 account-management keys and enforced as a uniform 403 (an admin currently gets 404 on `users/<id>/*`) | §28 items 4, 5; §29 |
| Changing your own email needs `current_password`; display name, full name and phone do not | §28 item 5 |
| `staff_note` is overwritten on each save, editable at any status, and audit-logged with the old and new values | — |
| `owed_total` = `grand_total − net payments` over orders that are unpaid or partially paid and not cancelled or returned | — |

### 16.2 Delivery — one pull request per phase

| Phase | Items | Status |
|---|---|---|
| 0 — fiscal-year window fix | prerequisite for 4.2 and the reports | **DONE 2026-09-26** (PR #6) |
| 1 — docs-only corrections | 4.4, 5.1, 1.4 | **DONE 2026-09-26** (PR #7) |
| 2 — account self-service | 1.2, 1.3, 1.6, 1.7 | **DONE 2026-09-26** (PR #8) |
| 3 — catalogue admin reads | 2.4 (non-sales part), 3.1–3.6, 3.8–3.11 | **DONE 2026-09-26** (PR #10) |
| 4 — stock ledger balance | 3.7 (migration) | **DONE 2026-09-26** (PR #11) |
| 5 — order admin console | 2.7, 4.1–4.3, 4.6, 4.8, 4.10–4.12 (migrations) | **DONE 2026-09-26** (PR #13) |
| 6 — order reports | 2.1–2.3, 2.4 (units), 2.5, 2.6, 4.5 | **DONE 2026-09-26** (PR #14) |
| 7 — review moderation | 4.7, 4.9 (migration) | **DONE 2026-09-26** (PR #15) |
| 8 — company admin and media | 5.2, 5.3 | **DONE 2026-09-26** (PR #16) |

**Track status: complete (2026-09-26).** Every non-deferred item is shipped. The frontend should retire the matching `*.pending.ts` stubs and re-sync its contracts.

### 16.3 Deferred

- ~~**1.1 Self-service password reset.**~~ **DONE 2026-09-26** for staff, in §17 Phase 2 (the
  concept was revised in Phase 0 and the email channel built in Phase 1).
- ~~**1.5 MFA backup codes.**~~ **DONE 2026-09-26** in §17 Phase 2, in the app's own model rather
  than `otp_static`, which stores codes in plain text and would open the OTP-gated Django admin.
- ~~**2.1 Yesterday's "stock at risk".**~~ **DONE 2026-09-26** in §17 Phase 6: a daily snapshot
  (`snapshot_stock_at_risk`) that the trading report reads for yesterday.
- ~~**Product views from anonymous visitors.**~~ **DONE 2026-09-26** in §17 Phase 6: an
  identity-free per-product daily counter fed by a public view beacon.

---

## 17. Track 11 — Email channel, account recovery, backup codes, and remaining gaps (2026-09-26)

Owner request of 2026-09-26: integrate email (SMTP credentials to come), allow
recovery on both portals, add MFA backup codes, make both portals'
authentication production-ready, and fix the remaining documented gaps. The
concept files were revised first: `concepts/authenticate.txt`, `customers.txt`,
`notifications.txt` (now decided), `orders.txt` and `project_overview.txt`.

### 17.1 Owner decisions (2026-09-26)

| Decision | Rulebook gate |
|---|---|
| Email via a **database outbox plus a worker command**, Django's SMTP backend; no Celery, no Redis, no new package | §28 items 10, 15 |
| Staff email reset for admins and the superadmin, **only for accounts with a confirmed authenticator**; the second factor is always required afterwards; staff MFA stays optional for admins | §28 items 4, 5 |
| Staff MFA gains **ten single-use backup codes**, keyed-hashed under a dedicated key; they never open `/admin/` | §28 item 4 |
| Customers: **emailed code on a new device**, or on every login with "always ask"; trusted devices use a secret cookie, not the device id | §28 item 4 |
| Customers must **verify their email before checkout**; registration becomes **non-revealing** (always "check your email") | §28 items 4, 8 |
| Customer account deletion **anonymizes and keeps orders**; it is refused while an order is open | §20 |
| Order emails cover the **customer lifecycle only**; announcements are **staff-triggered** to verified, opted-in customers with one-click unsubscribe | — |
| Anonymous product views are **counted only**, with no visitor identity; yesterday's stock-at-risk comes from a daily snapshot | — |
| **Declined:** auto-cancel of unpaid orders, invoice, contact form, holiday closures | — |
| **Prerequisite:** rotate the leaked legacy SMTP password before live credentials | §10 |

### 17.2 Delivery — one pull request per phase

| Phase | Scope | Status |
|---|---|---|
| 0 — concepts | Concept revisions, this section | done (PR #22) |
| 1 — notifications outbox | New app, settings, worker, delivery log | done (PR #23) |
| 2 — staff recovery | Verified unique staff email, email reset, backup codes, second-factor limit | done (PR #24) |
| 3 — customer email security | Verification and checkout gate, reset, email change, login codes, trusted devices, deletion, refresh cookie, account gaps | done (PR #25) |
| 4 — order emails | Lifecycle emails, my-orders date filters, billing address | done (PR #26) |
| 5 — announcements | Announce and unsubscribe | done (PR #27) |
| 6 — report history | Stock-at-risk snapshot, anonymous view counter | done (PR #28) |
| 7 — gap batch | Company image clearing, storefront cache headers, dead error codes, numeric range filters, audit source, stale notes | done (PR #29) |
| 8 — deploy contract | `deploy.md`, `deploy/` units and timers, env example, mail DNS | done (PR #30) |

**Track status: complete (2026-09-26).** Every phase has shipped. Before live email: rotate the leaked legacy SMTP password and publish SPF, DKIM and DMARC for the sending domain (`deploy.md` §4 (External prerequisites)). The next step is the first release (`/release 0.1.0` or later), which refreshes `deploy.md` rather than creating it.


---

## 18. Track 12 — Storefront requests (2026-09-19)

The storefront (`apps/mwi-web`) sent 60 requests as `shop_front.md`. The frontend team owns that file,
and it is not committed here. Every item was checked against `dev` @ `4de117f` on 2026-09-26. Track 11
had landed after the list was written, so several items were already done. Item numbers below are
theirs.

### 18.1 Owner decisions (2026-09-26)

| Decision | Rulebook gate |
|---|---|
| **Delivery fee stays staff-set** (4.1). No zones and no quote endpoint; the gap stays documented. A fee change now emails the customer (5.3) | §32 |
| **Search becomes typo-tolerant** (0.7): substring first, then a trigram-similarity fallback on the existing GIN indexes | — |
| **The PAN is public** (7.3) and joins a new `vat_registered` flag on the public profile. This reverses "never public" in `company/docs/API.md` | §28 item 8 |
| **New-app items are deferred** until their concepts are reviewed (§18.3) | §36 |
| Public reads **ignore** a customer token instead of refusing it (0.1). The image and logo streamers keep an optional staff check for draft previews | §28 item 4 |
| A cart line shows the stock count (`available_quantity`) **only** when it asks for more than is in stock (2026-09-27); stock stays hidden everywhere else | concepts/inventory.txt |
| Nothing is released yet, so the autocomplete shape (2.10), the masked staff `actor_label` (5.8) and `locked_until` on the lockout error (1.6) change in place under CHANGELOG `### Changed` | §28 item 8, §22 |

Design choices recorded with the decisions:
- The rating shown on cards is a copy on `Product` that `customers` maintains.
- "Popular" means page views over the last 30 NPT days.
- "Verified buyer" is computed live through a check `orders` registers with `customers`.
- Back-in-stock alerts are sent by a timer-driven command that polls stock, so inventory never calls customers.
- Image derivatives are fixed-width WebP siblings written at upload, with no schema change.

### 18.2 Status by item

| Status | Items |
|---|---|
| **Already shipped** before this track | 0.3 · 1.1 (at `customers/password/reset/` and `…/confirm/`) · 1.3 · 1.4 · 1.5 · 1.7 · 4.9 · 2.6 filter (spelled `attr.<code>_min` / `_max`) · 5.5 date filters (spelled `date_from` / `date_to`, plus `fiscal_year`) · 5.3 except delivery-fee changes |
| **Declined, or conflicts with a decision** | 1.8: registration is non-revealing (§17.1), so it cannot return tokens · 5.2 invoice, 7.6 contact form, 7.7 holiday hours: declined in §17.1 · 4.10: it served only the declined invoice |
| **Deferred** | 4.1 (§18.1) · 4.11 locations: its purpose was zone pricing · 5.1 tracking: belongs with §10's delivery methods |
| **Gated on a concept review** | 3.1 collections, 3.2 banners, 7.2 policy pages, 7.5 newsletter (`content`) · 3.3, 3.4 (`promotions`) · 4.2 (`payments`, plus §24 per gateway) · 4.8 guest cart (the `orders` concept defers it; changes cart ownership and auth) · 5.6 partial returns (`service`) |
| **Built in this track** | Every other item, by phase in §18.4 |

### 18.3 What unblocks the gated items

- **`content` and `promotions`:** the owner reviews `concepts/content.txt` and `concepts/promotions.txt`, then the `new-app` compatibility review runs.
- **`payments`:** additionally needs the §24 ratification of each gateway library.
- **Guest cart:** needs an `orders` concept revision, because an anonymous cart keyed by a client token is an ownership and auth change (§28 item 4).
- **Partial returns:** wait for `service`.
- **4.1 and 5.1:** return with §10's delivery-methods work.

### 18.4 Delivery — one pull request per phase

| Phase | Items | Status |
|---|---|---|
| 0 — concepts | Concept revisions (inventory, customers, company) and this section | done (PR #31) |
| 1 — contract fixes | 0.1, 0.2, 0.4, 0.5, 0.6, 0.7, 5.8 | done (PR #32) |
| 2 — product cards and detail | 2.1, 2.2, 2.3, 2.10, 2.11, 2.12 (read side, brand detail) | done (PR #33) |
| 3 — listing filters, sorts, facets | 2.4, 2.5, 2.6 (facet bounds), 2.7, 2.8, 2.9, 2.15 | done (PR #34) |
| 4 — cart and my orders | 4.3–4.7, 5.3 (fee change), 5.4, 5.5 (`status`), 5.7 | done (PR #35) |
| 5 — account, reviews, wishlist | 1.2, 1.6, 6.1–6.6 | done (PR #36; CI regression fixed in PR #37) |
| 6 — back-in-stock alerts | 6.7 | done (PR #38) |
| 7 — media and store profile | 2.12 (fields, category image), 2.13, 2.14, 7.1, 7.3, 7.4 | done (PRs #39, #40) |

**Track status: complete (2026-09-27).** Every build item shipped, in PRs #31–#40. Along the way, PR #37 fixed a CI slowdown that Phase 5 exposed: the policy engine's dependency walk had no planner statistics in test transactions. Operators upgrading past this track run `build_image_derivatives` once, and get the new `microworld-send-stock-alerts` timer with the email worker (`deploy.md` §11 step 11, §13).

### 18.5 Hand-back to the storefront

What the storefront team should do with `shop_front.md`: delete each shipped row, remove its workaround, and update `docs/COVERAGE.md`. The contracts to read are each app's `INTEGRATION.md`. Where the API differs from the proposal in `shop_front.md`, the shipped form is:

| Item | Shipped as |
|---|---|
| 0.1 | Public reads ignore any token. Drop the `PUBLIC` header stripping in `lib/api.ts` |
| 1.1 | `POST customers/password/reset/` and `…/password/reset/confirm/` (Track 11) |
| 1.2 | `GET customers/me/sessions/` returns `{ id, device_name, signed_in_at, last_used_at, is_current }`; `DELETE …/me/sessions/<id>/`; `POST …/me/sessions/revoke-others/` returns `{ revoked }`. Ids change on refresh, so re-read the list |
| 1.6 | `error.details.locked_until` on `CUSTOMERS_ACCOUNT_LOCKED`; no `Retry-After` (it is a lock, not a rate limit) |
| 1.8 | Declined: registration stays non-revealing |
| 2.1 / 2.2 / 2.3 | Cards carry `default_variant`, `price_min`, `price_max`, `rating_average` (one decimal), `rating_count`; variants carry `is_default` |
| 2.4 | `ordering=rating`, `ordering=popular` (page views, 30 days) |
| 2.6 | Range params are `attr.<code>_min` / `attr.<code>_max` (a dot); numeric facets carry `min` / `max` |
| 2.8 | Facets are disjunctive: remove the second sibling-list request |
| 2.10 | Autocomplete `data` is `{ products, categories, brands }` |
| 2.11 | Each `related` entry is a full ProductCard plus `product_id` and `relation` |
| 2.12 | Categories and brands carry `description`, `meta_title`, `meta_description`; categories carry `image_url`; `GET inventory/public/brands/<slug>/` |
| 2.14 | `?w=320|640|1024` on `inventory/images/<id>/file/` |
| 4.4 | `unavailable_reason` on every line; `available_quantity` only on an `insufficient_stock` line (owner decision) |
| 4.7 | `mode: "increment"` on `POST orders/cart/items/`. Drop `quantityToSend` |
| 5.4 | `product_slug` and `primary_image` on order lines, read live |
| 5.5 | `date_from` / `date_to` / `fiscal_year` / `status`, not `placed_from` / `placed_to` |
| 6.3 | `is_verified_purchase`: the reviewer holds a **delivered** order with the product |
| 6.5 | `GET customers/me/wishlist/?product=<id>`; there is no `is_wishlisted` on the product |
| 6.6 | `variant` on the wishlist entry (optional on `POST`) |
| 6.7 | `customers/me/stock-alerts/`: a verified email and an out-of-stock variant are required; one email within about 30 minutes of a restock |
| 7.1 / 7.3 / 7.4 | `whatsapp_number` (international form: `wa.me` link, digits without the `+`), `pan_number`, `vat_registered`, `map_url` on the public profile |
| Declined, deferred, gated | As listed in §18.2 and §18.3; those rows stay in `shop_front.md` |

---

## 19. Track 13 — Storefront requests, round 2 (2026-12-01)

The storefront (`apps/mwi-web`) sent 38 items and 12 questions as `changes_for_backend.md` (IDs
`INV-n`, `ORD-n`, `CUS-n`, `COM-n`, `PRO-n`, `CON-n`, `NOT-n`). The frontend team owns that file, and
it is not committed here. **It was written against `main` @ `fe5cba3`**, where the contracts are core
1.7.0, inventory 1.5.0, customers 1.1.0, orders 1.3.0 and company 1.1.0. Tracks 11 and 12 had landed
on `dev` but nothing had been released, so the list re-requests much that already exists. It also
predates several breaking changes (§19.5). Every item was checked against `dev` @ `da0b3e4` on
2026-12-08, in both the docs and the code.

### 19.1 Owner decisions (2026-12-08)

| Decision | Rulebook gate |
|---|---|
| **`on_sale` matches the card:** a product is on sale when the variant its card shows is active, in stock and has `compare_at_price > price`. Adds `ordering=discount`. Changed in place, because nothing is released | §28 item 8, §22 |
| **Colour swatches are built** (INV-3): a swatch display mode on an attribute, a hex colour on its values, and swatches on cards and variant coordinates | §20 |
| **A public bestsellers endpoint is built in `orders`** (INV-7): units sold under the §16.1 rule, published products only, cards without figures. "Popular" stays page views (§18.1) | §4, §16.1 |
| **Global attribute facets are deferred** (INV-6) until §3.6's facet amplification is fixed | §32 |
| **Department image and icon are not planned** (INV-4): the tiles and megamenu render categories, which carry `image_url` | §32 |
| **New-app items wait for concept review**, with `promotions` and `content` reviewed next. **Guest cart stays deferred:** it conflicts with §17.1's verify-before-checkout rule | §36 |
| **The first release follows this track**, so `main` carries the contract the storefront reads | §41.3 |

### 19.2 Status by item

| Status | Items |
|---|---|
| **Already shipped** | INV-1, INV-2, INV-8, INV-10, INV-11, INV-12, ORD-1, ORD-6, COM-1, CUS-1 to CUS-6, NOT-1 |
| **Built in this track** | INV-3, INV-5 (the remainder), INV-9 (the remainder), INV-13, ORD-5, INV-7 (the bestsellers endpoint; the `popular` sort shipped in §18) |
| **Partly shipped, the rest not planned** | INV-4 (category `image_url` shipped; department image and icon not planned) · INV-6 (facets appear on unscoped and search listings when every result shares one product type; the global flag is deferred behind §3.6) |
| **Declined** (§17.1, §18.1) | ORD-7 invoice · COM-2 holiday calendar · CUS-7 guest activity tracking · CON-4 contact form · ORD-2 delivery methods (the fee stays staff-set; returns with §10's delivery-methods work) |
| **Gated on a concept review** (§18.3) | PRO-1, PRO-2, CON-1, CON-2: reviewed and being built in §20 · CON-3 (deferred in §20.1) · ORD-4 (`payments`, plus §24 per gateway) · ORD-8 (`service`; whole-order returns now have a 7-day window) · ORD-3 (guest cart) |

### 19.3 Delivery — one pull request per phase

| Phase | Scope | Status |
|---|---|---|
| 0 — triage and doc fixes | This section; stale lines in orders, customers and core `INTEGRATION.md` and `deploy.md`; `concepts/content.txt` revision | done (PR #46) |
| 1 — inventory | INV-13, INV-9, INV-5, INV-3 (migration) | done (PR #47) |
| 2 — orders | ORD-5, INV-7 | done (PR #48) |
| 3 — first release | `/release`, which also refreshes `deploy.md` | done: v0.2.0 (release audit: Django 6.1.4, DRF 3.18.3, Pillow 13.0.0 for known vulnerabilities) |

### 19.4 Hand-back to the storefront

**Read `main` at the `v0.2.0` tag** (the first release, 2026-12-08). Every contract named below is in it.
Re-run the contract intake from that tag, and check §19.5 before anything else. Where the API
differs from the proposal in `changes_for_backend.md`, the shipped form is:

| Item | Shipped as |
|---|---|
| INV-1 | Each `related` entry is a full ProductCard plus `product_id` (equal to `id`) and `relation` (`accessory` \| `similar`). Use it directly, and drop the same-category stand-in |
| INV-2 | `video_url` on ProductDetailPublic is `""` when unset (not null), otherwise any `https://` URL of up to 500 characters, **not only YouTube**. Show the button when it is non-empty; open a non-YouTube URL in a new tab, or hide the button for it |
| INV-3 | `Attribute.display_as` (`text` \| `swatch`) and `AttributeValue.swatch_hex` (`#RRGGBB` uppercase, `""` when unset). Cards carry `swatches: [ { id, code, value, swatch_hex } ]` (at most 6, variant axes only); each `variants[].coordinates` item carries `display_as` and `swatch_hex`; facet attributes carry `display_as` and their values `swatch_hex`. Draw a neutral dot or the name when `swatch_hex` is `""` |
| INV-4 | Categories carry `image_url` (null when unset) on `/public/navigation/`, which feeds the category tiles. Department image and icon: not planned; keep the slug → emoji map |
| INV-5 | `?on_sale=true` matches the card: its own variant is discounted and in stock. `ordering=discount` sorts by percent off on that variant. No percentage field: compute `1 − price ÷ compare_at_price` |
| INV-6 | Without `category`, attribute facets appear when every result shares one product type, so a search for one model gets its specs. Mixed-type results get brand and price facets only. Keep the "pick a category" stand-in |
| INV-7 | `ordering=popular` exists now: product-page views over the last 30 Nepal-time days. Use it for "Most Popular". The units-sold home strip is `GET /api/v1/orders/public/bestsellers/?days=30&limit=12` (public; `days` 1–90, `limit` 1–24): ProductCards best first, no figures, `[]` with no sales |
| INV-8 | Flat `rating_average` (number, 1 decimal, null with no reviews) and `rating_count` on ProductCard and ProductDetailPublic, and `ordering=rating`. Show "Top Rated" |
| INV-9 | `?release_years=2024,2023` (any of them, at most 10) beside `?release_year=` / `?release_year_min=`; `meta.facets.release_years: [ { year, product_count } ]`, newest first, counted without any year filter |
| INV-10 | Autocomplete `data` is `{ products, categories, brands }`. Products (up to 10) are `{ id, name, slug, category_slug, primary_image?, price? }`; categories and brands (up to 5 each) are `{ name, slug }`. Changed in place, with no `?shape=` param |
| INV-11 | `?w=320`, `640` or `1024` on `/api/v1/inventory/images/<id>/file/` returns a WebP copy, or the original when it is not wider. Any other `w` is a 400. Brand logos and category images take no `w` |
| INV-12 | `?attr.<code>_min=` / `?attr.<code>_max=` (inclusive); numeric facets carry `min` and `max` |
| INV-13 | `unit` on each coordinate (`"GB"` or `""`); render `value` and `unit` with your own spacing |
| ORD-1 | `primary_image: { url, alt_text } \| null` on CartItem and OrderItem, read live, next to `product_slug` |
| ORD-2 | Declined for now (§18.1): the fee stays staff-set, and the customer is emailed when it changes. **Q8, the wording at checkout, is the store owner's call**; until they give it, use the sentence already in your Meanwhile |
| ORD-5 | `GET /api/v1/orders/mine/by-number/<order_number>/` → OrderDetail; case-insensitive; another customer's number is `NOT_FOUND` (404) |
| ORD-6 | `?status=`, `?date_from=` / `?date_to=` (`YYYY-MM-DD`, Nepal-time days) and `?fiscal_year=` (`2082/83`) on `GET orders/mine/` |
| ORD-8 | Not built. A whole-order return is accepted only within **7 days of delivery** (`ORDERS_RETURN_WINDOW_CLOSED`, 400); state that on the form |
| CUS-1 | `POST customers/password/reset/` `{ email }` (always 202) and `…/password/reset/confirm/` `{ token, new_password }`; `POST customers/verify-email/` `{ token }`; `POST customers/me/verify-email/resend/`. Emailed links open `/verify-email#token=…`, `/reset-password#token=…` and `/revert-email#token=…` on the storefront. The token is in the fragment, so these must be real routes. Build the screens |
| CUS-2 | Shipped, and **it replaces the localStorage design** in staging and production: see §19.5 |
| CUS-3 | `is_verified_purchase` on ReviewPublic (the reviewer has a **delivered** order with the product); `?ordering=newest\|highest\|lowest`; `?rating=1…5`; `meta.rating.breakdown` `{ "5": n, … "1": n }` (named `breakdown`, not `distribution`) |
| CUS-4 | Recently viewed leaves out any product the storefront would not show: unpublished, or under an inactive brand, category or department |
| CUS-5 | `POST customers/me/email/` `{ new_email, current_password }` → 202 Profile with `pending_email`. The new address confirms through `verify-email/`; the old address gets a revert link |
| CUS-6 | `POST customers/me/delete/` `{ password }` → 202 code challenge, then `…/me/delete/confirm/` `{ challenge_id, code }`. The account is anonymised and its orders are kept. An open order or money owed returns 409 `CUSTOMERS_DELETION_BLOCKED` with `details.order_numbers` |
| CUS-7 | Declined. `POST inventory/public/products/<slug>/view/` counts a page view with no identity (it feeds `ordering=popular`); call it on every product view, signed in or not |
| COM-1 | `whatsapp_number` on the public profile, in international form (`+9779801234567`), or `""` when unset (hide the button then). Link: `https://wa.me/` plus the digits without `+`. Also new: `map_url`, `pan_number`, `vat_registered` |
| NOT-1 | Shipped. Customers get an email when an order is placed, confirmed, shipped, delivered or cancelled; when a return is requested, accepted or declined; when a payment or refund is recorded; and when the delivery fee changes. Only verified customers are emailed. Account email covers verification, codes, password reset and email change |
| Declined, deferred, gated | As in §19.2; those rows stay in `changes_for_backend.md` |

**Answers to the questions (their §11):**

| Q | Answer |
|---|---|
| 1 | No. The deployed build is the first release, `v0.2.0`, cut from `dev` after this track (§19.1); deploy that tag. |
| 2 | The storefront origin goes in `CORS_ALLOWED_ORIGINS`, exactly (scheme, host, port). It is also the `Origin` allow-list for customer login, login/verify, refresh and logout. The origin itself is the operator's input (`deploy.md` §7). |
| 3 | It must be same-site. The API host shares the storefront's registrable domain (for example `api.<domain>` and `<domain>`); a storefront on an unrelated domain cannot keep a shopper signed in (`deploy.md` §4). |
| 4 | 15 minutes. `CUSTOMERS_ACCOUNT_LOCKED` carries `error.details.locked_until` (ISO 8601 UTC); there is no `Retry-After`, because it is a lock, not a rate limit. |
| 5 | Yes, 10/hour per IP is intended. Registration is now non-revealing and sends mail, so the cap also limits mail abuse. |
| 6 | Still 120/minute per IP, but successful public reads carry `Cache-Control: public, max-age=60`, and the media streams have their own 600/minute `storefront_media` budget. Facets now come with the listing (`include_facets=true`), so a listing load is navigation + brands + one listing call. |
| 7 | Publish time (`-published_at`, then `-created_at`). Not `release_year`. |
| 8 | The store owner's wording; to follow. |
| 9 | Unpaid orders never expire (owner, §17.1: payment is settled out of band). Stock is consumed when the order is placed, so there is no "held for N hours" to show. |
| 10 | Confirmed: on `ORDERS_CART_EMPTY` after a submit, re-fetch `GET orders/mine/` and route to the new order. Checkout also requires `expected_total`; a mismatch is 409 `ORDERS_CHECKOUT_PRICE_CHANGED` with `details.current_total`. |
| 11 | No longer undifferentiated. Every `AUTHENTICATION_FAILED` carries `error.details.reason`. Refresh only on `token_not_valid`; any other reason means sign in again. Never route the login endpoints through the refresh interceptor (`CUSTOMERS_OTP_REQUIRED` is also a 401). |
| 12 | Fixed: the order-number year is the Gregorian year in Nepal time. |

### 19.5 Breaking changes the storefront has not seen

These landed in Tracks 11 and 12 and the 2026-09-27 audit. They change flows the storefront has
already built against `main`, so they come before any new item. The authority is `CHANGELOG.md`
`### Changed` and each app's `INTEGRATION.md`.

1. **Register returns no tokens.** `POST customers/register/` always answers **202** with empty `data`,
   whether or not the address already has an account. Show "check your email". Do not sign in
   automatically after registering.
2. **Sign-in can need an emailed code.** `POST customers/login/` from an untrusted device answers 401
   `CUSTOMERS_OTP_REQUIRED` with a challenge in `error.details`. Finish at `customers/login/verify/`
   `{ challenge_id, code, device_id, trust_device }`; resend at `customers/login/resend/`. Login takes JSON
   only (415 otherwise).
3. **Checkout needs a verified email** (403 `ORDERS_CHECKOUT_EMAIL_UNVERIFIED`) **and `expected_total`**
   (a 409 when it is stale). Existing accounts start unverified.
4. **Refresh tokens move to cookies in staging and production.** The refresh token and the
   trusted-device secret travel only in HttpOnly cookies on `/api/v1/customers/`, never in a response
   body. Send `credentials: "include"` on login, login/verify, refresh and logout. Development still
   returns them in the body. The localStorage design works only in development.
5. **Auth failures carry a reason** (Q11 above).
6. **Autocomplete returns an object** (INV-10 above).
7. **Public reads ignore any token.** Drop any header stripping for public routes.
8. **Facets are disjunctive**: one listing request with `include_facets=true` gives the sibling counts.

---

## 20. Track 14 — Promotions and content (2026-12-08)

The storefront's remaining top-priority items need two new apps: PRO-1 (deals with a countdown) and
PRO-2 (coupon codes) in `promotions`, and CON-1 (curated collections) and CON-2 (policy pages) in
`content` (`changes_for_backend.md` §8–§9, §19.2 above). The owner delegated the concept files and asked
for them to be drafted from those requests and built. `concepts/promotions.txt` and
`concepts/content.txt` were rewritten on 2026-12-08 and approved with the decisions below.

### 20.1 Owner decisions (2026-12-08)

| Decision | Rulebook gate |
|---|---|
| **Deals are hand-picked:** a campaign lists variants, each with its own deal price, live between a start and an end in Nepal time. The deal price is what the cart, checkout, staff-placed orders and reorders charge while it runs. No percentage or category-wide rules, no bundles | §36 |
| **A coupon skips deal-priced items:** it discounts only regular-price lines, and its minimum spend is measured over them | §36 |
| **Revenue is net of coupons:** the discount is spread over the eligible lines and recorded per line; revenue, top sellers and bestsellers count line totals minus that share, and summaries show the discount given. This amends the §16.1 revenue rule | §36, §16.1 |
| **Collections are hand-picked and ordered**, not saved filters. Their product page accepts the catalogue's listing filters | §36 |

Design choices recorded with the decisions (`concepts/promotions.txt` "Pricing rules"):
- A variant can be in only one published campaign at a time over overlapping windows; an overlap is refused, not resolved by priority.
- The shopper always pays the lower of the deal price and the regular price.
- A coupon on the cart is evaluated live and kept when it stops applying, shown with its reason; checkout charges what the cart showed, and the existing `expected_total` check catches drift.
- Coupon limits count redemptions minus reversals. Cancelling an order gives the use back; a return does not.
- Coupons are online-checkout only.
- Inventory reads deals through a provider that `promotions` registers, so inventory never imports `promotions` (the `register_purchase_checker` pattern). `orders` calls `promotions` services; `promotions` stores an order's id and number as plain values, with no foreign key, so the two apps do not depend on each other at the model level (changed while building Phase 2).
- Page bodies are Markdown, and HTML tags are refused on write.
- **CON-3 is deferred:** the storefront has not said which fields the hero, tiles and menu columns need. It returns when they send them.

### 20.2 Delivery — one pull request per phase

| Phase | Scope | Status |
|---|---|---|
| 0 — concepts and plan | `concepts/promotions.txt` and `concepts/content.txt` rewritten; revision notes in the orders, inventory, company and overview concepts; this section | done (PR #52) |
| 1 — deals (PRO-1) | New `promotions` app: campaigns and their variants, staff CRUD, public live campaigns and their products. `deal` on ProductCard and VariantPublic. Cart, checkout and staff-placed orders charge the deal price; order lines snapshot the regular price and the campaign | done (PR #53) |
| 2 — coupons (PRO-2) | Coupons and redemptions, staff CRUD; apply and remove on the cart; discount on cart, checkout and order; reversal on cancellation; revenue net of coupons | done (PR #54) |
| 3 — policy pages (CON-2) | New `content` app: pages, staff CRUD, public list and read | done (PR #55) |
| 4 — collections (CON-1) | Collections with images and ordered products, staff CRUD, public list, detail and filtered product listing | done (PR #56) |

**Track complete 2026-12-08.** The owner decided to release it as `0.3.0` (§41.3); the diff since
`v0.2.0` is additive.

## 21. Track 15 — The WhatsApp MVP (2026-12-08)

The owner will sell personally over WhatsApp: the storefront is a catalogue that hands the shopper to a
WhatsApp conversation. That settles most of the open questions left by §6–§10 and §20.

### 21.1 Owner decisions (2026-12-08)

| Decision | Rulebook gate |
|---|---|
| **No online payment integration in the MVP.** Track 3 (§6) is dropped for now | §36 |
| **No cart in the MVP storefront.** The built cart, checkout and coupon endpoints stay in place, **dormant**: not deprecated or removed, so online ordering can be switched on later without new work. Staff-placed orders still record WhatsApp sales | §28 item 7 (not triggered: nothing is removed) |
| **No shopper accounts in the MVP storefront** and **no SMTP.** Emails stay queued in the outbox; staff password reset is done by a superadmin. Shopper sign-up would need SMTP first | §28 item 9 (not triggered) |
| No delivery-fee wording at checkout (no checkout); **delivery methods declined** for now | §36 |
| **Returns: a 3-day rule**, as a constant (was 7 days, §17.1/2026-09-27), replacing the service/RMA app (§9) | §36 |
| **Home hero (CON-3, part):** several rotating slides, each a product, a YouTube video URL, a quote and an optional **display-only** alternate price (shown, never charged; it may read as a discount), with an optional Nepal-time window. Tiles and menu columns are not requested | §36 |
| **Blog and FAQ** in `content`. Sitemap and banners are built in the storefront | §36 |
| **Product compare** is storefront-only; no backend | — |
| **Database backup button** (superadmin): queued, run on the server with `pg_dump` by a scheduled job, never downloadable over HTTP; **keep the last 14** | §28 items 9, 15 (a scheduled job and two environment variables), §1.1 |
| **Fix the listed technical debt**, including consolidating the access checks (§4 item 4) | §28 item 5 (given) |

### 21.2 Delivery — one pull request per phase

| Phase | Scope | Status |
|---|---|---|
| 0 — housekeeping | This section; stale statuses in §3, §6–§14 | done (PR #57) |
| Release `0.3.0` | Promotions and content (§20) on `main` | done (`v0.3.0`) |
| 1 — returns | `RETURN_WINDOW_DAYS` = 3, docs and tests | done |
| 2 — performance | §3.5 order number allocated last; §3.6 grouped facet aggregate; §3.12 the two missing indexes | done |
| 3 — access checks and small debts | §4 item 4 (`IsStaff` / `IsCustomer`); company uploads stripped of metadata; the unknown-host log noise (CHANGELOG `### Deferred`) | done |
| 4 — hygiene re-check | §11, item by item; §3.13 items 5, 6 and 8 | done |
| 5 — FAQ and blog | `content`: FAQ items and blog posts, staff CRUD, public reads | done |
| 6 — home hero | `content`: hero slides, staff CRUD, public list | done |
| 7 — database backups | A superadmin-only backup trigger and history, a scheduled runner, retention of 14 | done (new app `backups`) |
| 8 — owner follow-ups | SMTP optional in staging and production; §3.13 item 3 (fee changes off the timeline) | done |
| Release `0.4.0` | Phases 1–8 on `main` | done (`v0.4.0`) |
| 9 — `to_status` choices | §3.13 item 4: `to_status` a `ChoiceField` (a changed error code, so after `0.4.0`) | reversed 2026-12-12 (no breaking change before `1.0.0`) |

