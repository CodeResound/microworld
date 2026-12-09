# Integration — Notifications

**Owner app:** `notifications`
**Version:** 1.7.1
**Status:** Active
**Created:** 2026-09-26

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | The test email needs a verified superadmin address |
| 1.2.0 | 2026-09-26 | AI (Claude Opus 5.5) | Product announcements (`admin/announcements/…`, 4 endpoints) and the public one-click unsubscribe (`unsubscribe/<token>/`, GET and POST) — ROADMAP.md §17 Phase 5. Additive |
| 1.0.0 | 2026-09-26 | AI (Claude Opus 5.5) | Initial integration contract — 4 staff endpoints: the delivery log (list, detail), retry of a failed message, and the superadmin test email |
| 1.3.0 | 2026-09-26 | AI (Claude Opus 5.5) | §4 Announcement `products`: snapshots taken from 2026-09-26 carry the inventory ProductCard's newer fields (`default_variant`, `price_min`, `price_max`, `rating_average`, `rating_count`); older ones do not (ROADMAP.md §18 Phase 2) |
| 1.4.0 | 2026-09-27 | AI (Claude Opus 5.5) | §2 inbound note: customers queues back-in-stock alerts (template `customer_back_in_stock`). No endpoint change |
| 1.5.0 | 2026-09-27 | AI (Claude Opus 5.5) | Worker behaviour behind existing endpoints: account and order mail is sent ahead of announcement mail; announcement fan-out is paced by the marketing backlog; a customer whose stored address is undeliverable is skipped; an email cancelled while being sent stays `cancelled`. No shape change |
| 1.5.1 | 2026-09-27 | AI (Claude Opus 5.5) | §2: `customers` is now a registered newsletter-audience provider (this module no longer imports customers; a missing provider fails loudly with a 500 instead of sending to nobody) and `inventory` is one service call (`published_product_cards`) instead of selector + serializer reuse. Internal refactor: no endpoint, shape, behaviour or error-code change |
| 1.7.1 | 2026-12-09 | AI (Claude Opus 5.5) | §2, §6: SMTP is optional for a deployment; without it every message stays `queued` (owner decision 2026-12-09). No shape change |
| 1.7.0 | 2026-12-08 | AI (Claude Opus 5.5) | §4 Announcement `products`: snapshots taken from 2026-12-08 carry inventory's ProductCard `deal` as it stood at creation (ROADMAP.md §20 Phase 1). Additive |
| 1.6.0 | 2026-12-08 | AI (Claude Opus 5.5) | §4 Announcement `products`: snapshots taken from 2026-12-08 carry inventory's ProductCard `swatches` (ROADMAP.md §19 Phase 1). Additive; older snapshots keep their shape |

---

## 1. Module

- **Name:** Notifications — the store's one outbound email channel. Other modules queue messages (account security, order updates, product announcements) into a database outbox; a separate worker process sends them through SMTP and records every attempt. Over HTTP it exposes the **staff delivery log** ("did we actually send it?"), a superadmin test email for proving the mail configuration, staff **product announcements** (the only marketing mail), and the **public one-click unsubscribe** those announcements link to. Other customer-facing mail (verify, reset, login codes, order emails) is triggered through the customers, authenticate and orders modules' own endpoints.
- **Base path:** `/api/v1/notifications/`
- **Auth:** every `admin/…` endpoint needs a Bearer **staff** access token with administrator authority (`is_staff`), issued by the authenticate module; `admin/test-email/` additionally needs the superadmin tier. `unsubscribe/<token>/` is **PUBLIC**: the signed token in the path is the credential.
- **Status:** active

## 2. Requires

| Depends on | Kind | Why | What breaks without it |
|------------|------|-----|------------------------|
| `core` | framework | Response envelope, pagination, the date-window and fiscal-year filter parsing, the superadmin check | Responses lose their shape; the log's date filters and the test email's tier check stop working |
| `authenticate` | framework | Supplies the staff request user for the `is_staff` gate, and the superadmin's own verified email address as the test recipient | Every endpoint returns 401/403; the test email has no recipient |
| `audit` | service call | Retry and test-email actions each emit one central audit event through the audit module's `record_event` service, inside the write transaction | Those two actions fail outright |
| `company` | selector call | Every email's layout carries the store name from the company profile | Rendering falls back to "Microworld" only when no profile exists; a failing company read fails the queueing call |
| `customers` | registered provider | Announcements read the audience (active, not deleted, email verified, newsletter opted in), and the one-click unsubscribe turns the newsletter off, through the one newsletter-audience provider the customers module registers at start-up (dependency inversion — this module never imports customers); the customers side records the consent change and cancels the customer's queued announcement mail | With no provider registered, creating an announcement, the unsubscribe `POST` and retrying a failed announcement email each answer a 500 naming the missing provider, and the worker logs its announcement fan-out step as failed every cycle (announcements stay `queued`) — never a silent send to nobody or a dropped unsubscribe. All other mail is unaffected |
| `inventory` | service call | An announcement's products are checked as published and snapshotted in inventory's public ProductCard shape by one inventory service (`published_product_cards`) | Nothing can be announced |
| SMTP relay | external | The worker delivers through the relay configured by the operator (`EMAIL_HOST` and credentials). Optional: a deployment without `EMAIL_HOST` has delivery off | With no relay configured (the WhatsApp MVP), every message stays `queued` with no attempts and is sent once a relay is configured; with a relay that fails, messages retry and end `failed`. Either way nothing reaches an inbox |

**Consumed by (inbound):** authenticate and customers queue security mail and register the per-purpose renderers that create its links and codes; customers also registers the newsletter audience; orders queues transactional order and payment emails (template `order_update`); customers queues transactional back-in-stock alerts (template `customer_back_in_stock`, from its `send_stock_alerts` job). No other module calls this one over HTTP.

## 3. Conventions

- **Response:** project envelope — `{ success: true, message, data, meta }`. `message` is `"Requeued."` on retry, `"Test email queued."` on the test email, `"Announcement queued."` on create, `"Cancelled."` on cancel, a confirmation sentence on the two unsubscribe calls, and an empty string on the other reads. Messages are informative, not contractual.
- **Error:** `{ success: false, error: { code, message, details }, meta }`; `details` carries one key per invalid query parameter on a validation failure.

```json
{ "success": false, "error": { "code": "NOTIFICATIONS_EMAIL_NOT_RETRYABLE", "message": "Only a failed transactional or marketing email can be retried.", "details": {} }, "meta": {} }
```

- **Auth failures:** `AUTHENTICATION_REQUIRED` (401) — no token; `AUTHENTICATION_FAILED` (401) — bad or expired token, revoked session, or a customer token; `PERMISSION_DENIED` (403) — not an administrator, or not a superadmin on the test email.
- **Pagination:** the delivery log and the announcement list. `?page=` and `?page_size=` (default 20, max 100); `data` is a bare array and `meta` is `{ count, page, page_size, next, previous }` with absolute `next`/`previous` URLs or `null`.

```json
{ "success": true, "message": "", "data": [ { "id": "0b8f2c4e-6a1d-4f3b-9e27-5c8d1a2b3c4d", "category": "transactional", "template_key": "system_test", "to_email": "owner@example.com", "subject": "Test email from Microworld", "status": "queued", "attempts": 0, "entity_type": "", "entity_id": "", "last_error": "", "next_attempt_at": "2026-09-26T10:00:00Z", "sent_at": null, "created_at": "2026-09-26T10:00:00Z" } ], "meta": { "count": 1, "page": 1, "page_size": 20, "next": null, "previous": null } }
```

- **Throttling:** the project default for authenticated callers (1000/hour); `unsubscribe/<token>/` 30/minute per IP (scope `notifications_unsubscribe`, which replaces the anonymous default).
- **Superadmin-only:** `admin/test-email/` declares `requires_superadmin` in the registry (see the project contract §4); read the flag rather than hardcoding it.
- **Unsubscribe tokens:** made of URL-safe characters (`A–Z a–z 0–9 - _`) and `:`. Use the token exactly as it appears after `#token=` in the email link, as one path segment; percent-encoding it is also accepted. The fragment carries nothing else. The public POST needs no CSRF token and accepts a JSON, form or empty body. A trip returns `RATE_LIMIT_EXCEEDED` (429) with `Retry-After`.
- **IDs:** UUID strings.
- **Times:** ISO 8601 UTC. No BS calendar fields (this is a staff operational log).
- **List/search/filter/order params:** the delivery log takes `status`, `category`, `template`, `recipient` (case-insensitive substring of the address), `date_from`/`date_to` (`YYYY-MM-DD`, inclusive, Nepal-time days on `created_at`) and `fiscal_year` (`2082/83` form). Ordering is fixed: newest first.

## 4. Models

**EmailRow** — `{ id, category:[enum], template_key, to_email, subject, status:[enum], attempts, entity_type, entity_id, last_error, next_attempt_at, sent_at?, created_at }`
- Metadata only: **no endpoint ever returns an email body.**
- A `security` row has an empty `subject` always, and an empty `to_email` until it is sent. Its link or code was never stored, so nothing about it can be shown or resent.
- `entity_type`/`entity_id` name what the message is about (for example an order), or are empty.
- `last_error` is a short technical reason (an SMTP error class and code, or a cancellation reason), empty when none.

**EmailDetail** — EmailRow plus `{ account_type?:[enum], account_id, expires_at?, delivery_attempts:[DeliveryAttempt] }`
- `account_type` is empty when the message belongs to no account.
- `expires_at` is set on security rows only.

**DeliveryAttempt** — `{ attempt_number, outcome:[enum], detail, created_at }`
- Oldest first. One per try; append-only.

**Announcement** — `{ id, subject, intro, products:[ProductCard], status:[enum], audience_size, queued_count, pending_count, sent_count, failed_count, cancelled_count, created_by_username?, created_at, completed_at?, cancelled_at? }`
- `products` is a list of the inventory module's public **ProductCard** shape — `{ id, name, slug, brand_name, category_slug, short_description, is_featured, price?, compare_at_price?, availability, primary_image?:{ url, alt_text } }` — snapshotted when the announcement was created (a later price change or archive does not alter the email). Announcements created from 2026-09-26 also carry the card's newer fields (`default_variant`, `price_min`, `price_max`, `rating_average`, `rating_count`), and those created from 2026-12-08 also `swatches` and `deal` (the inventory module's **Deal** `{ campaign, code, price, ends_at, ends_at_bs }` or null, **as it stood when the announcement was created** — compare `deal.ends_at` with now before showing a countdown); older snapshots do not, so treat those as optional.
- `audience_size` is how many customers qualified at creation (0 is accepted: the announcement completes on the worker's next cycle with no email). `queued_count` is how many emails the worker has created so far; the other four count those emails by delivery status now (`pending` = queued or sending) and add up to `queued_count`. An email stopped because its customer unsubscribed mid-send, or by a cancel, counts as `cancelled`, even if the relay had already been handed it at that moment. A customer whose stored address is not a valid email address is skipped and never counted, so `queued_count` can finish below `audience_size`.
- `completed_at` is when every recipient had an email created, not when they were delivered; delivery continues after it (watch `pending_count`).
- `created_by_username` is null only if the announcing account was removed.
- Each announcement email appears in the delivery log with `category` `marketing`, `template_key` `announcement`, `entity_type` `announcement` and `entity_id` = the announcement id (filter the log by `?template=announcement`).
- `intro` is plain text; it is shown escaped, never as markup.

**UnsubscribeResult** — `{ list: "newsletter" }`
- The same body for every valid link, whatever state the account is in — GET and POST alike — so the page cannot, and does not need to, say "you were already unsubscribed".

### Worked examples

`GET /api/v1/notifications/admin/announcements/<id>/` → 200, **Announcement** (as `data`) mid-send:

```json
{
  "id": "7c1e2d3f-4a5b-4c6d-8e9f-0a1b2c3d4e5f",
  "subject": "New laptops this week",
  "intro": "Two new gaming laptops just arrived.",
  "products": [
    { "id": "3f8e2a10-6c1d-4b7a-9e52-8d4f0a1b2c3d", "name": "Zephyrus G14", "slug": "zephyrus-g14", "brand_name": "ASUS", "category_slug": "laptops", "short_description": "14-inch, RTX 4060", "is_featured": true, "price": "250000.00", "compare_at_price": null, "availability": "in_stock", "primary_image": { "url": "/api/v1/inventory/images/a1b2c3d4-e5f6-4a70-8b1c-2d3e4f5a6b7c/file/", "alt_text": "Zephyrus G14 front" } }
  ],
  "status": "sending",
  "audience_size": 412,
  "queued_count": 200,
  "pending_count": 150,
  "sent_count": 48,
  "failed_count": 1,
  "cancelled_count": 1,
  "created_by_username": "demo.manager",
  "created_at": "2026-09-26T10:00:00Z",
  "completed_at": null,
  "cancelled_at": null
}
```


`GET /api/v1/notifications/admin/emails/<id>/` → 200, **EmailDetail** (as `data`) for a message that failed once, then went out:

```json
{
  "id": "0b8f2c4e-6a1d-4f3b-9e27-5c8d1a2b3c4d",
  "category": "transactional",
  "template_key": "system_test",
  "to_email": "owner@example.com",
  "subject": "Test email from Microworld",
  "status": "sent",
  "attempts": 2,
  "entity_type": "",
  "entity_id": "",
  "last_error": "",
  "next_attempt_at": "2026-09-26T10:01:04Z",
  "sent_at": "2026-09-26T10:01:06Z",
  "created_at": "2026-09-26T10:00:00Z",
  "account_type": "staff",
  "account_id": "1",
  "expires_at": null,
  "delivery_attempts": [
    { "attempt_number": 1, "outcome": "retry", "detail": "SMTPServerDisconnected", "created_at": "2026-09-26T10:00:04Z" },
    { "attempt_number": 2, "outcome": "sent", "detail": "", "created_at": "2026-09-26T10:01:06Z" }
  ]
}
```

## 5. Enums

- `EmailRow.category: security | transactional | marketing`
- `EmailRow.status: queued | sending | sent | failed | cancelled`
- `EmailDetail.account_type: staff | customer` (or empty)
- `DeliveryAttempt.outcome: sent | retry | failed | skipped`
- `Announcement.status: queued | sending | completed | cancelled` — `queued` until the worker's first cycle, `sending` while the audience is being turned into emails (200 per cycle, pausing while 400 announcement emails are still waiting to be sent, so a large audience stays `sending` for as long as the send rate needs), `completed` once every recipient has an email (delivery continues; watch the counts), `cancelled` when staff stopped it

Status meanings: `queued` — waiting for the worker (or for its next retry time); `sending` — claimed by the worker now; `sent` — the relay accepted it (not proof of inbox delivery); `failed` — the relay refused it permanently, or six tries failed, or a security send failed once; `cancelled` — not sent on purpose (expired, recipient cap reached, account changed or deleted).

## 6. Dependency order

- A delivery-log row needs another module (or the test email) to have queued a message
- A retry needs a row in `failed` status that is not `security`
- The test email needs a superadmin account with a verified email address `(authenticate module)`
- Actual sending needs the operator to run the worker and configure SMTP (outside the API). Without SMTP, every message, the test email included, stays `queued`; the API does not say whether delivery is configured
- An announcement needs 1–12 **published** products `(inventory module)`; it reaches customers who verified their email and opted in to the newsletter `(customers module)`
- An unsubscribe link comes only from an announcement email

**Start here:** `POST /api/v1/notifications/admin/test-email/` as the superadmin, then read the new row in `GET /api/v1/notifications/admin/emails/`.

## 7. Endpoints

### Delivery log — `/api/v1/notifications/admin/emails/`

**Use it when:** the admin "Delivery log" screen, and answering "I never got the email" for a customer or colleague.
**Methods:**
- `GET /api/v1/notifications/admin/emails/` — list, newest first, filterable (permission: `notifications.outbound_email.list`, risk: low)
- `GET /api/v1/notifications/admin/emails/<id>/` — one message and its attempts (permission: `notifications.outbound_email.read`, risk: low)
**Send (create/update):** none.
**Returns:** list[EmailRow] (paginated); EmailDetail for one.
**Requires state:** an administrator (`is_staff`) token.
**Side effects:** none.
**Notes:**
- `sent` means the SMTP relay accepted the message. Bounces after acceptance are not tracked.
- Rows are kept 12 months, then removed.
**Errors:**
- `VALIDATION_ERROR` (400) — unknown `status` or `category`, a malformed date or fiscal year, or `date_to` before `date_from`; one key per bad parameter in `error.details`.
- `NOT_FOUND` (404) — unknown id (detail only).

### Retry a failed email — `/api/v1/notifications/admin/emails/<id>/retry/`

**Use it when:** a transactional or marketing message ended `failed` (for example the relay was down for hours) and staff want it sent again.
**Methods:**
- `POST /api/v1/notifications/admin/emails/<id>/retry/` (permission: `notifications.outbound_email.retry`, risk: medium)
**Send (create/update):** none — no body.
**Returns:** EmailDetail, with `status: "queued"` and `attempts: 0`.
**Requires state:** an administrator token; the message is `failed` and its category is not `security`.
**Side effects:** the message goes back into the queue for the worker; one central audit event `(audit module)`. The same stored content is resent.
**Notes:**
- Security messages (verification, reset, login codes) cannot be retried: tell the person to request a new one.
**Errors:**
- `NOTIFICATIONS_EMAIL_NOT_RETRYABLE` (409) — not `failed`, a security message, or an announcement email whose customer has since unsubscribed (or is no longer eligible) or whose announcement was cancelled.
- `NOT_FOUND` (404) — unknown id.

### Send a test email — `/api/v1/notifications/admin/test-email/`

**Use it when:** the superadmin's "Mail settings" screen — proving the SMTP configuration after credentials are set or changed.
**Methods:**
- `POST /api/v1/notifications/admin/test-email/` (permission: `notifications.outbound_email.send_test`, risk: medium, superadmin only)
**Send (create/update):** none — no body. The recipient is always the caller's own verified account email.
**Returns:** EmailRow of the queued message, with HTTP **202**.
**Requires state:** a superadmin token; that account has a verified email address (authenticate module: verify it first).
**Side effects:** one message queued (it is sent by the worker within seconds if it is running); one central audit event `(audit module)`.
**Notes:**
- Poll the row's detail to see the relay's answer in `delivery_attempts`.
**Errors:**
- `NOTIFICATIONS_RECIPIENT_MISSING` (400) — the superadmin account has no verified email address.
- `PERMISSION_DENIED` (403) — an admin, not a superadmin.

### Announcements — `/api/v1/notifications/admin/announcements/`

**Use it when:** the admin "Announce" action on selected products, and the announcements list with progress. The list has no filters; it is newest first.
**Methods:**
- `GET /api/v1/notifications/admin/announcements/` — newest first, paginated, with counts (permission: `notifications.announcement.list`, risk: low)
- `POST /api/v1/notifications/admin/announcements/` — announce products (permission: `notifications.announcement.create`, risk: high)
- `GET /api/v1/notifications/admin/announcements/<id>/` — one, with progress (permission: `notifications.announcement.read`, risk: low)
**Send (create/update):**
- create: `product_ids` (1–12 product UUIDs, required; repeats are ignored); `subject` (optional string, ≤ 120 — line breaks and repeated spaces become single spaces; blank becomes "New at <store name>"; `null` is a `VALIDATION_ERROR`); `intro` (optional plain text, ≤ 1000, line breaks kept)
**Returns:** paginated list[Announcement] | Announcement (201 on create).
**Requires state:** an administrator token; every product published `(inventory module)`.
**Side effects:** create records the announcement and one central audit event `(audit module)`; within seconds the worker starts turning the audience into marketing emails, 200 recipients per cycle, and sends them at the store's configured send rate. It adds more only while fewer than 400 are waiting, and account and order emails are always sent first, so a large announcement takes a while and never delays a login code. Each email lists the products (linked to the storefront's `/products/<slug>`, with the primary image), carries the store's footer, an unsubscribe link to the storefront's `/unsubscribe#token=…` page, and one-click `List-Unsubscribe` headers.
**Notes:**
- Announcing is never automatic on publish; each announcement is a deliberate staff action. Nothing limits how often staff announce: agree a cadence.
- Poll the detail for progress: `status`, then the counts.
**Errors:**
- `NOTIFICATIONS_ANNOUNCEMENT_PRODUCTS_INVALID` (400) — a product is unknown or not published; `details.product_ids` is the list of those product UUIDs (strings).
- `VALIDATION_ERROR` (400) — no products, more than 12, a bad UUID, or an over-long subject or intro.
- `NOT_FOUND` (404) — unknown id (detail).

### Cancel an announcement — `/api/v1/notifications/admin/announcements/<id>/cancel/`

**Use it when:** "Stop sending" on an announcement still in progress.
**Methods:**
- `POST /api/v1/notifications/admin/announcements/<id>/cancel/` (permission: `notifications.announcement.cancel`, risk: medium)
**Send (create/update):** none.
**Returns:** Announcement with `status: "cancelled"`.
**Requires state:** an administrator token; the announcement is `queued` or `sending`, or `completed` with at least one email still waiting (`pending_count` > 0).
**Side effects:** no further recipients are added; its emails still waiting are cancelled (those already sent or being sent are not recalled); one central audit event `(audit module)`.
**Errors:**
- `NOTIFICATIONS_ANNOUNCEMENT_NOT_CANCELLABLE` (409) — already cancelled, or completed with no email left waiting (sent and failed emails are both finished).
- `NOT_FOUND` (404) — unknown id.

### Unsubscribe — `/api/v1/notifications/unsubscribe/<token>/` — **PUBLIC**

**Use it when:** the storefront's `/unsubscribe` page (reads the token from its URL fragment, shows a confirm button that POSTs), and mail providers' built-in "Unsubscribe" button, which POSTs to this URL directly (RFC 8058).
**Methods:**
- `GET /api/v1/notifications/unsubscribe/<token>/` — check the link and describe it; changes nothing (permission: `notifications.newsletter.unsubscribe_read`, risk: low)
- `POST /api/v1/notifications/unsubscribe/<token>/` — unsubscribe (permission: `notifications.newsletter.unsubscribe`, risk: medium)
**Send (create/update):** none needed. A JSON body, an empty body, or the one-click form body `List-Unsubscribe=One-Click` are all accepted.
**Returns:** UnsubscribeResult (200) with a confirmation `message`.
**Requires state:** a token from an announcement email. It does not expire and keeps working after the server's signing key is rotated.
**Side effects:** POST turns `newsletter_opt_in` off for that customer, records it in their consent history (with the IP, the consent wording version, and that it came from the link) `(customers module)`, and cancels any announcement email still queued for them. Order and account emails are unaffected. Nothing happens, with the same 200 answer, if the customer already unsubscribed or deleted the account. GET never changes anything, so link scanners cannot unsubscribe anyone.
**Errors:**
- `NOTIFICATIONS_UNSUBSCRIBE_INVALID` (400) — the token was not issued by this server (damaged or forged).
- `RATE_LIMIT_EXCEEDED` (429) — 30/minute per IP.

## 8. Flows

**Prove the mail configuration (superadmin)**
1. `POST /api/v1/notifications/admin/test-email/` → 202 EmailRow `{ id, status: "queued" }`.
   - Failure `NOTIFICATIONS_RECIPIENT_MISSING` → the superadmin sets and verifies their email first (authenticate module).
2. After a few seconds, `GET /api/v1/notifications/admin/emails/<id>/` → EmailDetail.
   - `status: "sent"` → configuration works.
   - `status: "queued"` with no attempts → the worker is not running; tell the operator.
   - `status: "queued"` with a `retry` attempt, or `failed` → show `delivery_attempts[].detail` (for example an authentication or connection error) to the operator.

**Investigate "I never got it" (admin)**
1. `GET /api/v1/notifications/admin/emails/?recipient=<part of address>&date_from=<day>` → the matching rows.
2. `GET /api/v1/notifications/admin/emails/<id>/` → the attempt history.
3. If `failed` and not `security`: `POST /api/v1/notifications/admin/emails/<id>/retry/` → EmailDetail `queued`.
   - Failure `NOTIFICATIONS_EMAIL_NOT_RETRYABLE` → for security mail, have the person request a new link or code; otherwise the row is not failed.

**Announce new products (admin)**
1. Pick published products in the product list → `POST /api/v1/notifications/admin/announcements/` `{ product_ids, subject?, intro? }` → 201 Announcement with `audience_size` (show "will reach N subscribers").
   - Failure `NOTIFICATIONS_ANNOUNCEMENT_PRODUCTS_INVALID` → deselect `details.product_ids` (not published).
2. Poll `GET /api/v1/notifications/admin/announcements/<id>/` → `status` moves `queued` → `sending` → `completed`; then watch `sent_count`/`failed_count`.
3. To stop: `POST /api/v1/notifications/admin/announcements/<id>/cancel/`.
   - Failure `NOTIFICATIONS_ANNOUNCEMENT_NOT_CANCELLABLE` → it already went out.

**Unsubscribe (customer)**
1. The email's link opens `/unsubscribe#token=<t>`; the page reads and clears the fragment and calls `GET /api/v1/notifications/unsubscribe/<t>/` to check it.
   - Failure `NOTIFICATIONS_UNSUBSCRIBE_INVALID` → "this link is broken; you can change newsletter settings in your account".
2. The confirm button → `POST /api/v1/notifications/unsubscribe/<t>/` → "you will no longer receive product announcements".

## 9. Gaps

- **Bounces are not tracked.** `sent` means the relay accepted the message; a later bounce or spam-folder placement is invisible here.
- **No body preview.** Staff cannot see what a message said. This is deliberate for security mail and a simplicity choice for the rest.
- **Retry resends stored content.** A message rendered before a template fix is resent as it was.
- **No per-recipient suppression list.** Addresses that hard-bounce are not suppressed automatically.
- **Every administrator reads the whole log**, including customer addresses, and can announce. The gate is `is_staff` (superadmin and admin alike); finer roles arrive only with per-key permission enforcement.
- **The storefront and API origins in the emails are deployment configuration.** Links open `<storefront origin>/unsubscribe#token=…` and `<storefront origin>/products/<slug>`; `List-Unsubscribe` holds `<API origin>/api/v1/notifications/unsubscribe/<token>/`. There is no `mailto:` unsubscribe.
- **No announcement scheduling, segments or preview.** An announcement goes to every subscriber as soon as it is created; there is no test send to staff, no audience filter, and no send-later.
- **No per-announcement frequency cap.** Nothing stops staff announcing daily.
- **Unsubscribe covers the newsletter only.** There is no separate `marketing_opt_in` channel yet; no email uses that consent.
