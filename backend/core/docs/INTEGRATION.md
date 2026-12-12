# Integration — Microworld Backend

**Owner app:** `core`
**Version:** 1.33.0
**Status:** Active
**Created:** 2026-08-18
**Purpose:** The entry point for anyone — human or AI — integrating a client against this backend from outside the repository. Read this file first, then the per-app `INTEGRATION.md` for each app you consume.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial project-level integration entry point for the Microworld remake: platform infrastructure ported (core + policy engine) with `authenticate` and `audit`; inventory reset to those three apps. The commerce apps (`inventory`, `customers`, `orders`, `company`) are rebuilt in subsequent sessions and join this inventory as they ship |
| 1.1.0 | 2026-08-18 | AI (Claude Fable 5) | Added `inventory` (`/api/v1/inventory/`) to the app inventory and dependency graph — the first commerce app, and **the first app with a public (unauthenticated) surface**: the storefront endpoints under `/api/v1/inventory/public/` plus two media-streaming routes. §10's "no public API surface" gap is corrected accordingly |
| 1.31.0 | 2026-12-09 | AI (Claude Opus 5.5) | ROADMAP.md §21 Phase 7: new app `backups` (§6 row, §7 edges); §4 the backup trigger and history join the superadmin-only set; §10 names them |
| 1.30.0 | 2026-12-09 | AI (Claude Opus 5.5) | ROADMAP.md §21 Phase 6: content gains the home hero (§6); its public hero read joins §3 public caching, §5 `storefront_read` and the §10 public surface; §7 the content → inventory edge gains the card service and the slide FK. §3's `VALIDATION_ERROR` example shows the real message, `Validation failed.`; §3 Times names the hero windows as Nepal time |
| 1.29.0 | 2026-12-09 | AI (Claude Opus 5.5) | ROADMAP.md §21 Phase 5: content gains the FAQ and the blog (§6). Its three new public reads (FAQ, blog list, blog post) join §3 public caching, §5 `storefront_read` and the §10 public surface; the blog cover stream is a fifth token-reading media route (§4) under `storefront_media` (§5) |
| 1.28.1 | 2026-12-08 | AI (Claude Opus 5.5) | §7 dependency graph: `company` no longer depends on `inventory`, and `content` takes its image validator from `core.media` (ROADMAP.md §11.1). No contract change |
| 1.28.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §20 Phase 4: content gains collections (§6); §3 Times: content reads a collection's window as Nepal time; §4: four token-reading media routes; §10: the collection routes are public. Its two new public reads join the 60-second cache and `storefront_read`; its collection image stream joins `storefront_media` (now four media routes). §7: content → inventory (FK and service call) and inventory's inbound collection provider. §3: `BAD_REQUEST` (400) also answers a request with more than one uploaded file, or over Django's size or field limits, inside an endpoint (was a 500) |
| 1.27.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §20 Phase 3: the `content` app joins the inventory (§6) and the graph (§7) — policy pages; its two public reads (the footer's page list and a page by slug) join §3 public caching, §5 `storefront_read` and the public surface (§10) |
| 1.26.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §20 Phase 2: coupons. §6 promotions row covers coupons and the redemption ledger; §7 gains `orders` → `promotions` (service call — evaluate, record and reverse a coupon use) and `promotions` → `customers` (FK — `CouponRedemption.customer`); `promotions` → `orders` stays absent (the ledger keeps the order id as a plain value) |
| 1.25.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §20 Phase 1: the `promotions` app joins the inventory (§6) and the graph (§7) — campaigns with hand-picked deal prices; inventory gains an inbound deal provider, orders prices lines through it; two promotions public reads join the public surface (§10), §3 public JSON caching and §5 `storefront_read`; §3 Times states that promotions reads an offset-less write as Nepal time (found by the §19.5 review) |
| 1.24.0 | 2026-12-08 | AI (Claude Opus 5.5) | ROADMAP.md §19 Phase 2: `orders` gains its first public endpoint, `public/bestsellers/` (storefront_read, cached) — §3 public JSON caching, §5 throttle scopes, §6 orders row, §7 the orders → inventory `published_product_cards` service call, §10 public surface list. The customer's `mine/by-number/` lookup needs no project-level change |
| 1.23.3 | 2026-12-08 | AI (Claude Opus 5.5) | §5: the storefront throttle scopes include `storefront_media` (600/minute/IP) on the three media routes (the text said two routes under `storefront_read`); found by the §19.5 review of the inventory contract |
| 1.23.2 | 2026-12-08 | AI (Claude Opus 5.5) | §4: the customer `Origin` check covers login and login/verify as well as refresh and logout (customers 3.0.0, 2026-09-27); this line still named only refresh and logout. Docs only: no behaviour change |
| 1.23.1 | 2026-09-27 | AI (Claude Opus 5.5) | §7: `notifications` no longer imports `customers` (the newsletter audience is a provider customers registers) or inventory's serializers (`published_product_cards` service call); `authenticate` and `customers` share `core.security` / `core.network.submitted_text` instead of carrying copies. Internal refactor: no endpoint change |
| 1.23.0 | 2026-09-27 | AI (Claude Opus 5.5) | §3 Error codes: new global codes `MALFORMED_REQUEST` (400, unparseable body), `NOT_ACCEPTABLE` (406), `UNSUPPORTED_MEDIA_TYPE` (415) with fixed messages — these used to arrive as an undocumented `ERROR` code with the parser's text — and `BAD_REQUEST` (400, a request refused before routing, e.g. a disallowed `Host`); Django's own 403 outside DRF now uses the envelope too. `?fiscal_year=` (every app that accepts it) now refuses a suffix that is not the following year (`2082/99` → 400 `VALIDATION_ERROR`; it used to be read as `2082/83`) |
| 1.22.0 | 2026-09-27 | AI (Claude Opus 5.5) | §3 Error codes and §4: the two staff credential gates, `AUTH_PASSWORD_CHANGE_REQUIRED` and `AUTH_MFA_ENROLLMENT_REQUIRED` (403), can answer any signed-in staff endpoint in any app; public media routes treat a gated session as anonymous. Behavior change, owner-approved hardening |
| 1.21.0 | 2026-09-27 | AI (Claude Opus 5.5) | §3 Error codes: an unrouted URL and a server error outside a DRF view now return the standard error envelope (`NOT_FOUND` 404 / `INTERNAL_SERVER_ERROR` 500) instead of an HTML page |
| 1.20.0 | 2026-09-27 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 6: §7 `customers` → `notifications` also carries back-in-stock alerts |
| 1.19.0 | 2026-09-27 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 5: §7 `orders` → `customers` gains the verified-buyer purchase checker |
| 1.18.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 4: §7 `orders` → `inventory` selector call for cart and order line pictures |
| 1.17.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 2: §7 `customers` → `inventory` gains a service call (the product's rating copy) |
| 1.16.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 1: §4 a public endpoint ignores any token it is sent (a signed-in shopper's JWT used to get 401 from the storefront reads); §7 `customers` → `inventory` gains a selector call (the storefront visibility rule on the wishlist and recently-viewed reads) |
| 1.15.0 | 2026-09-26 | AI (Claude Opus 5.5) | §6 `/health/` returns the running `version`; both probes answer over plain HTTP without redirect. Additive |
| 1.14.0 | 2026-09-26 | AI (Claude Opus 5.5) | Documented gaps closed (ROADMAP.md §17 Phase 7): §3 public JSON caching (`Cache-Control: public, max-age=60` on successful storefront reads); §10 the public-surface list names company's public profile and media, and each remaining gap says why it stays |
| 1.13.0 | 2026-09-26 | AI (Claude Opus 5.5) | Report history (ROADMAP.md §17 Phase 6): §5 the storefront view beacon's `storefront_view` scope (30/minute/IP); §7 `orders` → `inventory` gains the trading report's selector reads, and the `orders` → `customers` product-view read is gone |
| 1.12.0 | 2026-09-26 | AI (Claude Opus 5.5) | Product announcements and unsubscribe (ROADMAP.md §17 Phase 5): §4 the test email is superadmin-only too; §6 the notifications row; §7 `notifications` → `customers`, `inventory`; §10 `unsubscribe/<token>/` is public; §10's stale `staff`-tier note rewritten |
| 1.11.0 | 2026-09-26 | AI (Claude Opus 5.5) | §7: the `orders` → `notifications` edge (order lifecycle and payment emails) |
| 1.10.0 | 2026-09-26 | AI (Claude Opus 5.5) | Customer email security (ROADMAP.md §17 Phase 3): §3 `AUTHENTICATION_FAILED` carries `details.reason`; the customer sign-in in the Read-first box includes the emailed code; §5 `CUSTOMERS_OTP_RATE_LIMITED` is another 429 without `Retry-After`; §7 edges `customers` → `notifications` and `orders` → `customers` (checkout gate, deletion guard); §10 lists the customers public endpoints |
| 1.9.0 | 2026-09-26 | AI (Claude Opus 5.5) | §7: the `authenticate` → `notifications` edge. §19.5 review fixes: §4 lists all self-service auth endpoints, §5 names `AUTH_MFA_LOCKED` as a second 429 without `Retry-After`, §10 lists authenticate's public endpoints |
| 1.8.0 | 2026-09-26 | AI (Claude Opus 5.5) | Added `notifications` (`/api/v1/notifications/`) to the inventory and dependency graph — the outbound email channel and its staff delivery log |
| 1.7.0 | 2026-09-26 | AI (Claude Opus 5.5) | §3 Media URLs: relative, and versioned with `?v=`, so the day-long cache never serves a replaced image |
| 1.6.2 | 2026-09-26 | AI (Claude Opus 5.5) | Superadmin-only actions: the `users/*` declaration now matches enforcement (uniform 403), and the flag is also served over HTTP by the policy engine's endpoint and permission-tree reads |
| 1.6.1 | 2026-09-26 | AI (Claude Opus 5.5) | Refresh credential: stated the real cookie attributes and the same-site requirement for browser frontends; details in `authenticate/docs/INTEGRATION.md` §3 |
| 1.6.0 | 2026-08-18 | AI (Claude Fable 5) | Added `company` (`/api/v1/company/`) — the last commerce app; the remake's app inventory is complete. The "Planned" block is retired |
| 1.5.0 | 2026-08-18 | AI (Claude Fable 5) | Added `orders` (`/api/v1/orders/`) to the inventory and dependency graph — the first app that **writes another app's ledger** (stock, exclusively through inventory's `consume_stock_for_sale`/`restore_stock` services) and the completion of the commerce loop: cart → checkout → enforced status machine → payment facts |
| 1.4.0 | 2026-08-18 | AI (Claude Fable 5) | §19.5 consumer-review fixes (customers contract review): the stale "Read first" box claimed customer accounts do not exist while §6/§7 shipped them — replaced with the two-issuer rule; `AUTHENTICATION_FAILED` added to the global code list (it was emitted project-wide but listed nowhere); message-strings-not-contractual stated; the lockout 429's missing `Retry-After` documented |
| 1.3.0 | 2026-08-18 | AI (Claude Fable 5) | Added `customers` (`/api/v1/customers/`) to the inventory and dependency graph — the first app with **its own second identity surface**: customer JWTs with claims disjoint from staff tokens. §10's single-public-surface claim replaced by the three-surface rule (staff / customer / anonymous) |
| 1.2.0 | 2026-08-18 | AI (Claude Fable 5) | Two corrections from the §19.5 consumer review of the inventory contract: **the "rate-limit state is not exposed in headers" claim was false** — every 429 in this project carries `Retry-After` (guarded by `core/tests/test_error_headers.py`); and §5 now states that a scoped throttle **replaces** the global anon/user defaults rather than stacking, resolving an irreconcilable reading of the storefront's 120/minute against the 100/hour anonymous default |
| 1.32.0 | 2026-12-11 | AI (Claude Opus 5.5) | Content gains the home Browse sections (§6): staff pin categories; the public `public/home-sections/` read joins §3 public caching, §5 `storefront_read` and the §10 public surface; §7 the content → inventory edge gains the `HomeCategorySection.category` FK and the category rule, ranking and header services |
| 1.33.0 | 2026-12-12 | AI (Claude Opus 5.5) | Promotions: a campaign gains a description and an image (promotions §4). Its image stream, `campaigns/<id>/image/`, is a sixth token-reading media route (§4) under `storefront_media` (§5) and joins the §10 public surface |

---

> ## ⚠ Read first: how to authenticate
>
> There are **two token issuers**, one per portal, and their tokens are not interchangeable:
> - **Staff** — the `authenticate` app: `POST /api/v1/auth/login/` (username + password +
>   `device_id`). Contract: `authenticate/docs/INTEGRATION.md`.
> - **Customers** — the `customers` app: self-service `POST /api/v1/customers/register/` then
>   `POST /api/v1/customers/login/`, which on a new device emails a code finished at
>   `POST /api/v1/customers/login/verify/`. Contract: `customers/docs/INTEGRATION.md`.
>
> Two things still require out-of-band setup, and neither is resolvable from the client side:
> 1. **Base URL** — no host is published in this doc; obtain it from whoever runs the backend.
> 2. **The first staff account** — there is no self-service signup for staff. A backend operator
>    creates the initial superadmin with `python manage.py bootstrap_superadmin` (shell access
>    required); every other staff account is then provisioned in-app by a higher authority.

---

## 1. What this backend is

The Microworld backend: a single-vendor tech-store ecommerce API (Django + Django REST Framework, JSON only). Two portals consume it — an **admin portal** for store staff and a **public storefront** for customers. There is no server-rendered HTML surface other than Django admin at `/admin/`, and no GraphQL.

This repository is **backend-only**. It does not contain, and will not contain, frontend code. Its obligation to a consuming project is this documentation set.

## 2. Reading order for a consumer

1. **This file** — global conventions, auth, the app inventory, and the cross-app dependency graph.
2. **`<app>/docs/INTEGRATION.md`** for each app you consume — the endpoint-by-endpoint contract, including what each endpoint requires to function and what it changes.
3. **`core/policy_engine/docs/openapi.json`** — machine-readable paths, methods, permission keys, and risk levels, if you are generating a client.

Do **not** read app source, `API.md`, or `DATA_CONTRACT.md` to integrate. `API.md` and `DATA_CONTRACT.md` are maintainer-facing (they document database tables and internal rationale). The `INTEGRATION.md` files are the consumer contract.

## 3. Global conventions

Every app follows these unless its own `INTEGRATION.md` §3 explicitly states a deviation.

**Base path.** All endpoints are under `/api/v1/`. Breaking changes ship under a new prefix (`/api/v2/`); additive changes do not. A deprecated endpoint returns a `Deprecation: <date>` response header before removal.

**Success envelope.** The resource is always under `data`, never at the top level. `message` may be an empty string. `meta` is always present, `{}` when there is nothing to report.

```json
{
  "success": true,
  "message": "Policy applications retrieved.",
  "data": { "id": "550e8400-e29b-41d4-a716-446655440000", "key": "policy_engine" },
  "meta": {}
}
```

**Error envelope.** `error.details` is **always present** — an empty object `{}` when there are no field-level errors, and a map of field name to an array of messages when there are. Stack traces are never returned.

**Do not type `details` as `Record<string, string[]>`.** The field-name-to-messages shape is the common case, not a guarantee. An app may put a richer value under a key when a list of strings could not carry what the client needs to act. Type it as an open map of `unknown` and narrow per error code; each app's `INTEGRATION.md` §7 documents any code whose `details` is not the common shape.

```json
{
  "success": false,
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation failed.",
    "details": { "permission_key": ["Must be lowercase 'app.model.action'."] }
  },
  "meta": {}
}
```

**Error codes.** `APP_RESOURCE_REASON` in upper snake case (e.g. `AUTH_CREDENTIALS_INVALID`). Codes are stable — treat them as part of the contract. Global codes: `AUTHENTICATION_REQUIRED` (401 — no/malformed credentials), `AUTHENTICATION_FAILED` (401 — credentials presented but rejected: expired/revoked/stale session; the one global code that predates the `APP_RESOURCE_REASON` convention; `error.details.reason` names why — each app's contract lists its values (e.g. `token_not_valid`, `session_revoked`, `session_expired`, `session_stale`, `account_blocked`, `wrong_token_kind`); only `token_not_valid` (an expired access token) is fixed by a refresh — an addition, the code itself is unchanged), `PERMISSION_DENIED` (403), `NOT_FOUND` (404), `VALIDATION_ERROR` (400), `METHOD_NOT_ALLOWED` (405), `RATE_LIMIT_EXCEEDED` (429), `INTERNAL_SERVER_ERROR` (500), `MALFORMED_REQUEST` (400 — the request body could not be parsed, e.g. malformed JSON; `details` is `{}`, unlike `VALIDATION_ERROR`, because nothing was read to validate), `NOT_ACCEPTABLE` (406 — no response format satisfies the `Accept` header), `UNSUPPORTED_MEDIA_TYPE` (415 — the body's `Content-Type` is not accepted by the endpoint; send `application/json`, or `multipart/form-data` where an endpoint takes uploads), `BAD_REQUEST` (400 — refused before reaching any endpoint, e.g. a `Host` header this deployment does not serve, or refused while reading the body: more than one uploaded file in one request (every upload endpoint takes at most one file per request), or a body over Django's size or field-count limits; `details` is `{}`). `message` strings are informative, never contractual — branch on `error.code` only.

**Staff credential gates (403, every staff endpoint in every app).** Two `authenticate` codes can answer any signed-in staff call, before the endpoint's own checks: `AUTH_PASSWORD_CHANGE_REQUIRED` while the account still has a temporary password, then `AUTH_MFA_ENROLLMENT_REQUIRED` while a superadmin has no confirmed authenticator. They are not repeated in each app's contract. Only a few `authenticate` endpoints stay open (`GET me/`, `logout/`, `password/change/`, and at the MFA gate `mfa/enroll/` and `mfa/verify/`); `login` tells the client which step is pending (`must_change_password`, `mfa_enrollment_required`). Handle both globally in a staff client by routing to the matching setup screen. See `authenticate/docs/INTEGRATION.md` §3. Customer (shopper) tokens and public endpoints never meet them.

**Unrouted URLs and server errors use the same envelope.** A path that matches no route — e.g. `GET /api/v1/does-not-exist/` — returns 404 with `{ "success": false, "error": { "code": "NOT_FOUND", "message": "Not found.", "details": {} }, "meta": {} }`, an unexpected failure anywhere, including before a request reaches an endpoint, returns 500 with code `INTERNAL_SERVER_ERROR` in the same shape, and a request refused before routing returns 400 `BAD_REQUEST` (message `Bad request.`), also in the same shape. No error response carries HTML, exception text or a traceback.

**`?fiscal_year=` filters.** Wherever an app's list or summary endpoint accepts `?fiscal_year=`, the value is a Nepali fiscal year written exactly `YYYY/YY` with the second part the year after the first, zero-padded, e.g. `2082/83`. Anything else (`2082/99`, `2082/3`, `2082`) is 400 `VALIDATION_ERROR` with a `fiscal_year` entry in `error.details`. The year runs Shrawan 1 to the last day of Ashadh, in Nepal time.

> **An app may replace a global code with its own — do not write a single global handler and assume it fires.** Check each app's `INTEGRATION.md` §3 for the codes it actually emits, and branch on `error.code` per app rather than globally.

**Pagination.** Page-number based. `?page=` and `?page_size=` (default 20, max 100). A `page_size` above the maximum is **clamped, not rejected** — `?page_size=500` returns 100 rows and a 200, never a 400. This is the shared paginator's behaviour and applies to every paginated endpoint in every app. Do not guard against it client-side, and do not infer from a 200 that you received the page size you asked for; read `meta.page_size`.

**`data` is the bare array of results — it is NOT nested under a `results` key.** Page metadata lives in `meta`, never alongside the rows. `next`/`previous` are absolute URLs including scheme and host, or `null`.

A full `GET /api/v1/policy/apps/` response with every field populated:

```json
{
  "success": true,
  "message": "Policy applications retrieved.",
  "data": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "key": "policy_engine",
      "display_name": "Core Policy Engine",
      "description": "Registry of every endpoint, permission key, and dependency edge.",
      "current_version": "1.0.0",
      "is_active": true,
      "is_deprecated": false,
      "created_at": "2026-08-18T06:15:00Z",
      "updated_at": "2026-08-18T06:15:00Z"
    }
  ],
  "meta": {
    "count": 1,
    "page": 1,
    "page_size": 20,
    "next": null,
    "previous": null
  }
}
```

An unpaginated list endpoint returns the same bare array in `data` with `meta: {}`. Not every list endpoint paginates — each app's §3 states which do.

**Worked failure responses.** A 403 from a non-staff caller, and a 404 for an unknown key:

```json
{ "success": false, "error": { "code": "PERMISSION_DENIED", "message": "Staff access required.", "details": {} }, "meta": {} }
```

```json
{ "success": false, "error": { "code": "NOT_FOUND", "message": "Not found.", "details": {} }, "meta": {} }
```

**IDs.** Public identifiers are UUID strings. Auto-increment integer keys are never exposed. Some resources are addressed by a stable slug or key instead of a UUID; the owning app's §7 says which.

**Times.** ISO 8601, UTC. Timestamps are timezone-aware. A datetime **sent** without an offset is read as UTC — except by the promotions module, which reads its campaign and coupon windows, and the content module, which reads a collection's and a hero slide's `shows_from` / `shows_until`, as Nepal time (UTC+05:45) because staff enter them that way. Sending an explicit offset (`Z` or `+05:45`) is unambiguous everywhere.

**Money.** Decimal, serialized as a string to avoid float precision loss. Never parse as a native float.

**Media URLs.** Every image URL in a JSON response (company logos and hero, brand logos, product and category images, content's collection images and blog covers) is a **relative** path to a streaming endpoint, e.g. `/api/v1/inventory/brands/<id>/logo/?v=1787045400000000`. Prefix your API origin. Keep the query string as given: the bytes are served with `Cache-Control: public, max-age=86400`, and `v` changes whenever the owning record is saved, so a replaced image always arrives under a new URL. Product image URLs need no version, because every upload gets a new id.

**Public JSON caching.** A successful GET on a public storefront read (inventory's navigation, brands, product listing, product detail and autocomplete; company's public profile; customers' public review list; orders' public bestsellers; promotions' live campaigns and live campaign products; content's published pages, published page, live collections, live collection, FAQ, blog list, blog post, home hero and home Browse sections) carries `Cache-Control: public, max-age=60`, so a browser or CDN may reuse it for a minute. None of these responses depends on who asks. Errors, 429s, writes and every authenticated response carry no public cache header. Checkout always re-reads live prices and stock.

## 4. Authentication

JWT via SimpleJWT, sent as `Authorization: Bearer <access_token>`.

**Token issuance lives in the `authenticate` app** (`/api/v1/auth/`). `POST /api/v1/auth/login/`
(username + password + `device_id`) returns an access token; `POST /api/v1/auth/refresh/` rotates it.
See `authenticate/docs/INTEGRATION.md` for the full contract. Access tokens are **session-bound**:
the server re-validates the underlying session on every request, so blocking, logout, and password
change revoke access immediately regardless of token lifetime.

- Access token lifetime: 15 minutes (24 hours in development).
- Refresh credential: opaque, server-stored, rotated on use, with reuse detection (7-day absolute /
  12-hour idle lifetime). In staging and production it is a host-only `Secure; HttpOnly; SameSite=Lax`
  cookie on `/api/v1/auth/`, so a browser frontend must be same-site with the API (e.g. `admin.` and
  `api.` of one domain) and send requests with credentials included. In development it is returned in the
  login/refresh response body. See `authenticate/docs/INTEGRATION.md` §3.
- Customer tokens follow the same rules under their own names: the `microworld_customer_refresh` and
  `microworld_customer_device` (trusted device, 90 days) cookies on `/api/v1/customers/`, plus an
  allowed `Origin` on customer login, login/verify, refresh and logout (staging and production). See `customers/docs/INTEGRATION.md` §3.

**Getting a token today.** Create the initial superadmin with
`python backend/manage.py bootstrap_superadmin --username <name>`, then `POST /api/v1/auth/login/`.

**Authority tiers.** Staff accounts carry one of two tiers: `superadmin` (the store owner — the
platform authority, and the only tier that manages accounts and sessions) and `admin` (everyone who
works in the store, one login each). A third tier, `staff`, was removed on 2026-08-18; `audit`
events may still carry `actor_type: "staff"` from before that date. An admin reaches everything an
admin-portal client needs; what it cannot reach is account management (403). Do not assume a higher
tier inherits a lower tier's access.

**Superadmin-only actions.** A short, enumerated set of endpoints is reserved to `superadmin`:
account management (`/api/v1/auth/users/*`), the eight structural catalogue deletes in
`inventory`, the notifications test email (`/api/v1/notifications/admin/test-email/`), and the
database backup trigger and history (`/api/v1/backups/admin/runs/*`). Each declares `requires_superadmin` in its app's registry, so the set is discoverable
from `registry_export.json` (field `requires_superadmin`), `openapi.json` (`x-requires-superadmin`),
and at runtime from `GET /api/v1/policy/endpoints/<permission_key>/` and
`GET /api/v1/policy/permissions/tree/` (field `requires_superadmin`). An admin portal should read it
rather than hardcode the list. An admin calling any of these endpoints gets `403 PERMISSION_DENIED`
before any lookup. This is not a permission engine:
there are no roles or grants, only one authority comparison.

**Authorization today.** `authenticate`'s own protected self-service endpoints (`logout`, `me`, `password/change`, `mfa/*`, `me/email/verify/resend/`, own `sessions/*`)
are authenticated self-service (any signed-in user, acting on their own account). `core.policy_engine`
and `audit` use the interim check: authenticated **and** `is_staff` — which since the tier removal
is true for every account, so it is effectively "any signed-in staff-surface user". There is no role-
or permission-key-based enforcement in the request path yet — the Core Policy Engine *describes* the
permission surface but does not yet gate requests with it (`CLAUDE.md` §9).

Every endpoint denies by default. Any public endpoint is explicitly marked as such in its app's `INTEGRATION.md`. **A public endpoint ignores whatever token it is sent** — a shopper's customer JWT, a staff token, an expired one — so a client may attach its token to every call. Six public routes read a token at all: inventory's product image, category image and brand logo streams, content's collection image and blog cover streams, and promotions' campaign image stream, which let a valid staff session preview unpublished or not-live media and treat every other token as anonymous (including a staff session held at a credential gate, §3).

**Health checks** are the exception — `GET /health/` (liveness) and `GET /ready/` (readiness, includes DB connectivity) require no auth and are excluded from rate limiting.

## 5. Rate limiting

Project defaults: 100 requests/hour for anonymous callers, 1000/hour for authenticated ones. **An endpoint that declares its own throttle scope replaces these defaults entirely** — the storefront endpoints (inventory's, orders' public bestsellers, promotions' two public reads and its campaign image stream, content's nine public reads, and its two image streams) are governed solely by `storefront_read` (120/minute/IP, one bucket per IP across all of them), `storefront_search` (60/minute/IP), `storefront_media` (600/minute/IP, the six media routes: inventory's three, content's collection image and blog cover, and promotions' campaign image) and, for the product-view beacon, `storefront_view` (30/minute/IP); the 100/hour anonymous default does not stack on top of them. Exceeding a limit returns 429 **with a `Retry-After` header (seconds)**; remaining-quota state is not otherwise exposed. One caveat: the **non-throttle 429s** — the customers login lockout (`CUSTOMERS_ACCOUNT_LOCKED`), the customers code cap (`CUSTOMERS_OTP_RATE_LIMITED`) and the staff second-factor lock (`AUTH_MFA_LOCKED`) — carry no `Retry-After`; only true throttle trips (`RATE_LIMIT_EXCEEDED`) do.

## 6. App inventory

| App | Base path | Purpose | Contract |
|-----|-----------|---------|----------|
| `authenticate` | `/api/v1/auth/` | Platform identity: username/password login (+ TOTP MFA), session-bound JWT, revocable device sessions (max 3), forced first-login password change, and staff account + session management (one-tier hierarchy: superadmin manages admins; an admin manages no one) | `authenticate/docs/INTEGRATION.md` |
| `audit` | `/api/v1/audit/` | Central, immutable, cross-app activity/change history. Read-only over HTTP (staff); populated by other apps via an internal service call | `audit/docs/INTEGRATION.md` |
| `core.policy_engine` | `/api/v1/policy/` | Read-only registry of every endpoint in this backend: permission keys, risk levels, dependency edges, version history, change log | `core/policy_engine/docs/INTEGRATION.md` |
| `company` | `/api/v1/company/` | The store's own face: the enforced-singleton profile (identity, contacts, map pin, logos/hero) and weekly business hours with `is_open_now` derived in NPT. Public read (about/contact/footer + media streaming); Admin write, audited | `company/docs/INTEGRATION.md` |
| `customers` | `/api/v1/customers/` | The shopper: self-service accounts (register/login — session-bound customer JWT, deliberately separate from staff identity), profile + consents, address book, wishlist, reviews with staff moderation, behaviour/preference log. Three surfaces: public account endpoints, ownership-scoped customer self-service, staff admin oversight | `customers/docs/INTEGRATION.md` |
| `notifications` | `/api/v1/notifications/` | The one outbound email channel: a database outbox other apps queue messages into, sent by a separate worker process through SMTP with retry and an append-only attempt log. Security mail (verification, reset, codes) stores no body — its secret is created at send time. Over HTTP: the staff delivery log, retry of a failed message, a superadmin test email, staff product announcements (the only marketing mail), and the public one-click newsletter unsubscribe | `notifications/docs/INTEGRATION.md` |
| `orders` | `/api/v1/orders/` | The order lifecycle: per-customer cart, checkout with price/address snapshots and oversell-guarded stock consumption, an enforced status machine (pending → … → delivered / cancelled / returned) with an append-only customer-visible timeline, staff fulfilment queue, staff-entered payment facts with derived payment status — **no payment gateway by design**. Customer surface ownership-scoped; staff surface `is_staff`-gated; one public endpoint, the storefront's bestsellers (product cards ranked by units sold, no figures) | `orders/docs/INTEGRATION.md` |
| `inventory` | `/api/v1/inventory/` | The catalogue and stock backbone: classification (departments / category tree / brands / typed attributes), SKU-bearing variants owning price and stock, structured specifications, image galleries, an append-only stock ledger, and the **public storefront surface** (browse / filter / search / product detail / media streaming under `public/` — no auth, scoped throttles). Admin surfaces are staff-only (interim `is_staff`, §9) | `inventory/docs/INTEGRATION.md` |
| `promotions` | `/api/v1/promotions/` | Time-boxed sales: staff hand-pick variants into a campaign, each at a deal price, live between a start and an end in Nepal time. While live, inventory's cards and variants show the deal and the orders cart, checkout and staff-placed orders charge it. Coupons: staff-made codes (a percentage with an optional cap, or a fixed amount; a minimum spend, total and per-customer use limits, an optional window) that a shopper applies to the orders cart, taking money off the items not on a deal; each use and each give-back (on cancellation) is kept in a redemption ledger. Staff management is `is_staff`-gated; two public reads list the live campaigns and their product cards | `promotions/docs/INTEGRATION.md` |
| `backups` | `/api/v1/backups/` | On-demand database backups for the owner: the superadmin queues a run, a server job takes a `pg_dump` within about a minute and records its outcome, file name, size and SHA-256, and the newest 14 dumps are kept. Superadmin-only; **trigger-only** — no endpoint downloads, locates or restores a dump | `backups/docs/INTEGRATION.md` |
| `content` | `/api/v1/content/` | Editorial data for the storefront. Policy and help pages (return policy, warranty, terms): a Markdown body that may not contain HTML, SEO fields and a last-updated date. Curated collections (the storefront's featured pages and home cards): texts, colours, two images, an optional schedule and hand-picked, ordered products, whose grid is inventory's listing with `?collection=<slug>`. The FAQ (questions with Markdown answers grouped by topic), the blog (posts with a Markdown body and an optional cover) and the home hero (rotating slides: a product with its card, a YouTube video, a quote, an optional display-only price) and the home Browse sections (pinned categories, each with its top 16 product cards). Staff management is `is_staff`-gated; nine public reads give the footer's page list, one published page, the live collection cards, one live collection, the FAQ, the blog list, one blog post, the home hero and the Browse sections, plus public collection image and blog cover streams | `content/docs/INTEGRATION.md` |

**Routes outside `/api/v1/`.** `core` exposes three, and they are deliberately outside the registry-completeness guarantee in §9 (which covers `/api/v1/` only). They have no permission key and are not client API surface:

| Route | Auth | For consumers |
|-------|------|---------------|
| `GET /health/` | none | Liveness probe. Returns 200 `{ "status": "ok", "version": "<N.M.P>" }` while the process is up; `version` is the deployed release. Safe to poll; excluded from rate limiting; answers over plain HTTP too. |
| `GET /ready/` | none | Readiness probe, includes DB connectivity. Returns 200 only when able to serve. Safe to poll; excluded from rate limiting; answers over plain HTTP too. |
| `/admin/` | session login | Django's built-in admin UI for internal staff. **Not an API** — no JSON contract, no stable surface. Never integrate against it. |

## 7. Cross-app dependency graph

Assembled from each app's `INTEGRATION.md` §2 `Requires`. Use it to determine integration order: an app's dependencies must be usable before it is.

- `authenticate` → `core` (framework — including the shared auth primitives `core.security` and `core.network.submitted_text`), `django-axes` (framework), `rest_framework_simplejwt` (framework), `argon2-cffi` (framework), `django-otp` (framework — TOTP MFA), `audit` (service call — emits auth events to the central audit log, best-effort), `notifications` (service call — reset and verification links and security notices are queued in its outbox; this app registers the renderers that mint each link at send time)
- `audit` → `core` (framework), `authenticate` (framework — supplies the request user for the `is_staff` read gate)
- `core.policy_engine` → `core` (framework), `authenticate.User` (FK — the platform user model, since `AUTH_USER_MODEL = authenticate.User`), `rest_framework_simplejwt` (framework)
- `company` → `core` (framework), `authenticate` (framework — the `is_staff` gate on writes), `audit` (service call — profile and hours updates emit events)
- `customers` → `core` (framework — including the shared auth primitives `core.security` and `core.network.submitted_text`), `authenticate` (framework — the `is_staff` gate on admin oversight; FK — `Review.moderated_by` SET_NULL; **not** the customer's own identity, which this app owns), `inventory` (FK — `WishlistItem.product` CASCADE, `Review.product` PROTECT, `ActivityEvent.product` SET_NULL; serializer reuse — wishlist/recently-viewed embed inventory's ProductCard shape; selector call — those two reads apply inventory's storefront visibility rule, `publicly_visible_q`; service call — every review edit, deletion and moderation rewrites the product's rating copy through `refresh_product_rating`), `audit` (service call — staff block/restore/moderation, a customer's account deletion and an email-change revert emit events), `notifications` (service call — verification links, login and confirmation codes, reset links and security notices are queued in its outbox, and the `send_stock_alerts` job queues back-in-stock alerts; this app registers the renderers that create each link or code at send time, and the newsletter audience that announcements and the one-click unsubscribe read)
- `notifications` → `core` (framework), `authenticate` (framework — the `is_staff` gate and the superadmin's address for the test email), `audit` (service call — retry and test-email actions emit events), `company` (selector call — the store name in every email layout), `customers` (registered provider — the announcement audience and the one-click unsubscribe go through the newsletter-audience provider customers registers at start-up; no import, and a missing provider fails loudly), `inventory` (service call — announced products checked as published and snapshotted as ProductCards by `published_product_cards`), SMTP relay (external — the worker's transport). Inbound: `authenticate`, `customers` and `orders` queue mail through its services and register security renderers and recovery resolvers, and `customers` the newsletter audience (dependency inversion — `notifications` imports none of them)
- `orders` → `core` (framework), `customers` (framework — the customer token surface; FK — `Order.customer` PROTECT, `Cart.customer` OneToOne; service call — `order_placed` activity events; selector call — checkout resolves the caller's address book; checkout refuses an unverified email; a deletion guard registered with `customers.services.register_deletion_guard` names a customer's open orders so account deletion is refused while they exist, and a purchase checker registered with `register_purchase_checker` marks verified buyers on the public review list), `inventory` (**service call — the only path by which any app moves stock**: `consume_stock_for_sale` at placement, `restore_stock` on cancel/return, each writing the stock ledger with the order number as reference; selector call — the trading report's stock at risk (live and the daily snapshot) and product-view counts, the picture on cart and order lines (`primary_image_ref`), and the live deal that prices cart lines, checkout and staff-placed orders (`live_deals`, `effective_price`; promotions supplies the deals through inventory's provider registry, so orders imports nothing from promotions); service call — `public_deal` renders a cart line's `deal`; service call — `published_product_cards` renders the public bestsellers; FK — `OrderItem.variant` PROTECT, `CartItem.variant` CASCADE), `promotions` (service call — coupons only: `evaluate_coupon` on every cart read, on apply and, with the coupon row locked, at checkout; `record_redemption` at checkout; `reverse_redemption` when an order is cancelled), `authenticate` (framework — the `is_staff` gate on fulfilment; FK — `placed_by`, `recorded_by`, SET_NULL), `audit` (service call — staff placements, transitions, fee changes, and payment facts emit events), `notifications` (service call — the customer's order and payment emails, queued in the same transaction as the change)
- `inventory` → `core` (framework), `authenticate` (framework — access token + the interim `is_staff` gate on admin surfaces; FK — `Product.created_by`, `StockMovement.created_by`, both `SET_NULL`), `audit` (service call — every staff mutation appends one event), `Pillow` (framework — image content validation and ImageFields). The `orders` app consumes stock exclusively through `inventory.services.consume_stock_for_sale` / `restore_stock` (service call — see the `orders` edge above). Inbound: `promotions` registers a deal provider (`inventory.selectors.register_deal_provider`) that inventory's cards and variants, and the orders cart and placement through `inventory.selectors.live_deals`, read — inventory imports nothing from it. `content` registers a collection provider (`inventory.selectors.register_collection_provider`) that the public listing's `?collection=` reads; `content.CollectionItem` and `content.HeroSlide` reference `Product` (CASCADE), and content renders its home hero's cards through `services.published_product_cards` — inventory imports nothing from content either
- `promotions` → `core` (framework), `authenticate` (framework — the `is_staff` gate on staff endpoints), `inventory` (FK — `CampaignItem.variant` CASCADE; selector call — the variant's regular price when an item is added, and the storefront visibility rule `publicly_visible_q` on the public reads; service call — `published_product_cards` renders a live campaign's products; registered provider — `live_deals_for_variants`, registered with `register_deal_provider` at start-up), `customers` (FK — `CouponRedemption.customer` PROTECT: who used a coupon), `audit` (service call — every staff write emits an event). It imports nothing from `orders`: a redemption stores the order's id and number as plain values, so the two apps do not depend on each other at the model level
- `content` → `core` (framework), `authenticate` (framework — the `is_staff` gate on staff endpoints and the staff image preview), `audit` (service call — every staff write emits an event), `inventory` (FK — `CollectionItem.product` and `HeroSlide.product`, CASCADE, and `HomeCategorySection.category`, CASCADE; service call — the storefront-visibility rule, the product and category lookups, the category rule `public_category_q`, the Browse ranking `top_public_product_ids`, `public_category_summary`, and `published_product_cards` for the home hero's and the Browse rows' ProductCards). Inbound: `inventory`'s public listing reads a live collection's products through the provider content registers (`inventory.selectors.register_collection_provider`) — inventory imports nothing from content
- `backups` → `core` (framework — envelope, pagination, the superadmin check), `authenticate` (framework — the request user and its tier; FK — `BackupRun.requested_by`, SET_NULL), `audit` (service call — the request and each outcome emit events), the `run_backups` job and `pg_dump` (external — the host's PostgreSQL client, run by a timer as the service user). Inbound: none

Each edge appears in **both** apps' §2 sections — the depended-on app records what would break, the depending app records why it needs it.

## 8. Machine-readable artifacts

Generated from the endpoint registry, committed, and CI-checked for drift — they cannot silently fall out of sync with the code.

| Artifact | Path | Authoritative for |
|----------|------|-------------------|
| Registry export | `core/policy_engine/docs/registry_export.json` | Every registered endpoint: permission key, app/model, route, method, operation type, risk level, version, category, dependency edges |
| OpenAPI 3.1 | `core/policy_engine/docs/openapi.json` | Paths, methods, `operationId` (= permission key), `x-permission-key`, `x-risk-level`, bearer security, envelope components |
| Registry schema | `core/policy_engine/docs/registry_schema.json` | The JSON Schema for one registry entry |

**Limitation — read this before generating a client.** The OpenAPI document is authoritative for *paths, methods, permission keys, and risk*, but its request/response **body** schemas are generic: every operation returns the envelope with an opaque `data`. Field-level shapes live in each app's `INTEGRATION.md` §4 `Models`. A generated client will therefore have correct routes and auth but untyped payloads; type the payloads from §4.

## 9. Guarantees and non-guarantees

**Guaranteed.** Every routed `/api/v1/` endpoint is registered in the policy registry and appears in the artifacts above — CI rejects an endpoint that is not (`validate_policy_engine` rule 14). Every registered endpoint is documented in its app's `INTEGRATION.md` — CI rejects one that is not (`validate_integration_docs`). So the endpoint *inventory* is provably complete.

**Not guaranteed.** Prose field descriptions inside a documented endpoint are not mechanically verified against the serializer. If a payload field seems wrong, the code is authoritative and the doc is a bug — report it.

## 10. Gaps

- Request/response body schemas are not machine-readable (see §8). Generating them for every app is a separate, large effort.
- Permission-key-based authorization is not yet enforced in the request path (see §4); every endpoint has a registered permission key ready for that wiring, but no view consults one yet. Wiring it is an authorization change (`CLAUDE.md` §28 item 5) that needs its own approved session.
- **Three token surfaces exist — do not mix them.** Staff JWTs (`authenticate`), customer JWTs (`customers` — disjoint claims; each surface rejects the other's tokens), and the unauthenticated public surface: authenticate's `login`/`refresh` and its four emailed-link endpoints (`password/reset/`, `password/reset/confirm/`, `email/verify/`, `email/revert/`), inventory's storefront endpoints, the media routes, customers' `register`, `login`, `login/verify`, `login/resend`, `refresh`, `verify-email`, `password/reset`, `password/reset/confirm` and `email/revert`, the public product-reviews list, company's public profile and media, orders' `public/bestsellers/`, promotions' `public/campaigns/`, `public/campaigns/<code>/products/` and `campaigns/<id>/image/`, content's `public/pages/`, `public/pages/<slug>/`, `public/collections/`, `public/collections/<slug>/`, `collections/<id>/images/<kind>/`, `public/faq/`, `public/blog/`, `public/blog/<slug>/`, `blog/<id>/cover/`, `public/hero/` and `public/home-sections/`, and notifications' `unsubscribe/<token>/`.
- **There are two staff tiers, `superadmin` and `admin`** (a `staff` tier was removed on 2026-08-18). The interim §9 gate is `is_staff`, which both carry; finer per-role access is an authorization change (§28 item 5) pending the owner's authority design.
- **`superadmin` is not a superset of `admin`.** A superadmin administers accounts and sessions, reaches `core.policy_engine` and `audit` (which gate on `is_staff`), and alone reaches the §4 superadmin-only set, including the `backups` module. Business apps will define their own tier rules as they ship — do not build navigation that assumes tier inheritance.
- No host is published here. Every path in this documentation set is relative to a base URL you must obtain from the deploying team (locally, `http://localhost:8000`). There is no public sandbox environment.
- The first account requires shell access (`bootstrap_superadmin`, §4); there is no self-service signup for staff.
- A 429 carries `Retry-After`; remaining-quota state is not otherwise exposed in headers (§5).
