# API Documentation — Notifications

**Owner app:** `notifications`
**Version:** 1.2.4
**Status:** Active
**Created:** 2026-09-26
**Base prefix:** `/api/v1/notifications/`
**Auth:** Bearer staff access token AND `is_staff` on every `admin/…` endpoint (interim access pattern, `CLAUDE.md` §9.3). The test email additionally requires the superadmin tier (`core.permissions.require_superadmin`). `unsubscribe/<token>/` is **public** (documented per §9.1): the signed token is the credential.
**Throttle:** project default (`UserRateThrottle` 1000/hour) on `admin/…`; `unsubscribe/<token>/` uses the scoped `notifications_unsubscribe` throttle, 30/minute per IP (it replaces the anonymous default).
**Access level:** Staff (`admin/…`); superadmin (`admin/test-email/`); public (`unsubscribe/<token>/`).

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.2.4 | 2026-12-11 | AI (Claude Opus 5.5) | No HTTP contract change. §1.1: the delivery log drops an unused attempt count and defers the message bodies; §3.3 fan-out: one existing-key read and one insert per chunk instead of a savepoint, a check and an insert per recipient |
| 1.2.3 | 2026-09-27 | AI (Claude Opus 5.5) | Internal refactor, no behaviour change: §2 retry, §3 create, fan-out and §4 unsubscribe name the newsletter-audience provider customers registers (`handlers.register_newsletter_audience`) and `inventory.services.published_product_cards` instead of importing customers' selectors/services and inventory's serializer. With no provider registered those paths fail with a 500 rather than reaching nobody |
| 1.2.2 | 2026-09-27 | AI (Claude Opus 5.5) | §3 announcement list/detail and cancel: query access pattern names the new `idx_email_entity` index. No endpoint change |
| 1.2.1 | 2026-09-27 | AI (Claude Opus 5.5) | §3.3 fan-out: pauses while two chunks of marketing mail are queued, skips a recipient whose stored address is undeliverable; the worker claims security, then transactional, then marketing mail. No endpoint change |
| 1.2.0 | 2026-09-26 | AI (Claude Opus 5.5) | §3 announcements and §4 one-click unsubscribe (ROADMAP.md §17 Phase 5); marketing mail carries `List-Unsubscribe` + `List-Unsubscribe-Post`; migration `0002_announcements` |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | §2.2: the test email needs a verified address (staff email verification shipped, ROADMAP.md §17 Phase 2) |
| 1.0.0 | 2026-09-26 | AI (Claude Opus 5.5) | Initial API: the delivery log (list, detail), retry of a failed message, and the superadmin test email (ROADMAP.md §17, Phase 1) |

---

## Generic envelopes (referenced throughout)

**Success:**
```json
{ "success": true, "message": "...", "data": { ... }, "meta": {} }
```

**Error:**
```json
{ "success": false, "error": { "code": "ERROR_CODE", "message": "...", "details": {} }, "meta": {} }
```

The delivery-log list is paginated with the standard `meta` (`count`, `page`, `page_size`, `next`, `previous`); page size 20, max 100 (`?page_size=`).

**AI debugging notes (app-wide):**
- **Nothing here sends mail inline.** Every endpoint either reads the outbox or inserts a row. Mail leaves only through `python manage.py run_email_worker` (§15 spec in its docstring). "The test email never arrived" with a `queued` row means the worker is not running.
- **No endpoint ever returns a body.** `body_text` and `body_html` are excluded from every serializer, and security rows store no subject or body at all (`DATA_CONTRACT.md` §1). A security row's `to_email` is empty until the worker sends it.
- Business logic lives in `services.py`; the only domain error type is `NotificationsError` (`exceptions.py`), mapped to 409 in the retry view and 400 in the test-email view.
- Auth failures: `AUTHENTICATION_REQUIRED` (401), `AUTHENTICATION_FAILED` (401), `PERMISSION_DENIED` (403 — not `is_staff`, or not a superadmin on the test email).

---

## 1. Delivery Log

### 1.1 List — `GET /api/v1/notifications/admin/emails/`

**Policy key(s):** `notifications.outbound_email.list` (risk: low)
**Access:** staff.
**Query parameters:**
- `status` — one of `queued`, `sending`, `sent`, `failed`, `cancelled`
- `category` — one of `security`, `transactional`, `marketing`
- `template` — exact template key (e.g. `system_test`)
- `recipient` — case-insensitive substring of `to_email`
- `date_from`, `date_to` — `YYYY-MM-DD`, inclusive, Nepal-time days on `created_at`
- `fiscal_year` — `2082/83` form (§39.4), combinable with the dates
- `page`, `page_size`
**Response:** `data` = a list of rows, newest first, each: `id`, `category`, `template_key`, `to_email`, `subject`, `status`, `attempts`, `entity_type`, `entity_id`, `last_error`, `next_attempt_at`, `sent_at`, `created_at`.
**Validation rules:** an unknown `status` or `category`, a malformed date or fiscal year, or `date_from` after `date_to` → `VALIDATION_ERROR` with one key per bad parameter in `error.details`.
**Error codes:** `VALIDATION_ERROR` (400); auth codes.
**Query access pattern:** `selectors.list_emails` — one query with no aggregate (`attempts` is the stored counter) and the rendered bodies and `context` deferred, since a row never shows them; filters on `status`/`next_attempt_at` use `idx_email_due`, date windows use `idx_email_created`. `recipient` is an `icontains` scan, acceptable at a 12-month retention.

### 1.2 Detail — `GET /api/v1/notifications/admin/emails/<id>/`

**Policy key(s):** `notifications.outbound_email.read` (risk: low)
**Access:** staff.
**Response:** the §1.1 row plus `account_type`, `account_id`, `expires_at`, and `delivery_attempts` — a list of `{ attempt_number, outcome, detail, created_at }`, oldest first.
**Error codes:** `NOT_FOUND` (404) for an unknown id; auth codes.
**Query access pattern:** `selectors.get_email` — the row plus one prefetch of its attempts.

## 2. Actions

### 2.1 Retry — `POST /api/v1/notifications/admin/emails/<id>/retry/`

**Policy key(s):** `notifications.outbound_email.retry` (risk: medium)
**Access:** staff.
**Request:** no body.
**Response:** 200, `message: "Requeued."`, `data` = the §1.2 detail with `status: "queued"` and `attempts: 0`.
**Error codes:**
- `NOTIFICATIONS_EMAIL_NOT_RETRYABLE` (409) — the message is not `failed`, or it is a security message
- `NOT_FOUND` (404); auth codes
**Business rules:** the row is locked (`select_for_update`), reset to `queued` with `next_attempt_at = now`, and an audit event `email_retried` is written. A marketing (announcement) email is refused unless its announcement is not cancelled and the registered newsletter audience (customers, `handlers.get_newsletter_audience().is_recipient`) still counts the customer — consent is checked again. Security mail is never resent, because its secret would be stale: the person asks again and gets a fresh one. The stored rendering is resent unchanged — a retry does not re-render from current templates.

### 2.2 Test email — `POST /api/v1/notifications/admin/test-email/`

**Policy key(s):** `notifications.outbound_email.send_test` (risk: medium, `requires_superadmin`)
**Access:** superadmin only.
**Request:** no body. The recipient is always the caller's own **verified** account email — never request input.
**Response:** 202, `message: "Test email queued."`, `data` = the §1.1 row of the queued message.
**Error codes:**
- `NOTIFICATIONS_RECIPIENT_MISSING` (400) — the caller's account has no verified email address
- `PERMISSION_DENIED` (403) — not a superadmin; auth codes
**Business rules:** queued as a `transactional` message with template `system_test` and a fresh idempotency key; audit event `test_email_queued`. Use it on staging after SMTP credentials are configured, then read the row's attempts to see the relay's answer.

---

## 3. Announcements

### 3.1 List / create — `GET|POST /api/v1/notifications/admin/announcements/`

**Policy key(s):** `notifications.announcement.list` (low), `notifications.announcement.create` (high)
**Access:** staff. List is paginated, newest first.
**Request (create):** `{ "product_ids": ["<uuid>", …], "subject": "New laptops", "intro": "…" }` — `product_ids` 1–12 required; `subject` ≤ 120 and `intro` ≤ 1000 optional (Unicode-normalized; the subject is collapsed to one line; blank subject → `New at <store name>`).
**Response:** 201 / list of `{ id, subject, intro, products, status, audience_size, queued_count, pending_count, sent_count, failed_count, cancelled_count, created_by_username, created_at, completed_at, cancelled_at }`.
**Error codes:** `NOTIFICATIONS_ANNOUNCEMENT_PRODUCTS_INVALID` (400, `details.product_ids` = the unknown or unpublished ids); `VALIDATION_ERROR` (400); auth codes.
**Business rules:** `services.create_announcement` checks every product and snapshots it with `inventory.services.published_product_cards` (the published products among the ids, as ProductCard dicts) into `Announcement.products`; `audience_size` = the registered newsletter audience's `count()` now (customers: active, not deleted, verified, opted in). Writes an `announcement_created` audit event. Nothing is sent in the request.
**Query access pattern:** `selectors.list_announcements` (one query with `created_by`), then `attach_delivery_counts` on the page — one `GROUP BY (entity_id, status)` over the outbox rows whose `entity_type` is `announcement`, served by `idx_email_entity` (`entity_type`, `entity_id`, `status`), which also serves the cancel's queued-row update.

### 3.2 Detail — `GET /api/v1/notifications/admin/announcements/<id>/`

**Policy key(s):** `notifications.announcement.read` (low). **Response:** as §3.1. **Error codes:** `NOT_FOUND` (404).

### 3.3 Cancel — `POST /api/v1/notifications/admin/announcements/<id>/cancel/`

**Policy key(s):** `notifications.announcement.cancel` (medium).
**Response:** the announcement with `status: "cancelled"`.
**Error codes:** `NOTIFICATIONS_ANNOUNCEMENT_NOT_CANCELLABLE` (409 — already cancelled, or completed with no queued email left); `NOT_FOUND` (404).
**Business rules:** under a row lock: status `cancelled`, `cancelled_at`, and every `queued` outbox row of the announcement set `cancelled` (rows already `sending` finish). The worker's fan-out skips cancelled announcements. Audit event `announcement_cancelled`.

**Fan-out (worker):** `services.expand_announcements` runs each worker cycle before claiming mail. For each `queued`/`sending` announcement (row-locked, `skip_locked`), it reads the next 200 recipients after `cursor` (the registered newsletter audience's `recipients()`, customer primary-key order) and queues one marketing email each (`template_key` `announcement`, idempotency `announce:<announcement id>:<customer id>`, `entity_type` `announcement`, `account_type` `customer`), storing the one-click URL in the row's `context.list_unsubscribe`. Fewer than 200 → `completed`. The cursor and idempotency keys make a crashed or repeated cycle harmless. The fan-out does nothing in a cycle while `ANNOUNCEMENT_BACKLOG_CHUNKS` (2) × 200 marketing rows are already `queued` (due or waiting for a retry), so a large audience goes out at the worker's send rate instead of flooding the outbox. The worker claims security mail first, then transactional, then marketing, so an announcement never delays a login code or reset. Each chunk is set-based: one query reads which of its recipients' idempotency keys are already queued (a repeated chunk), the rest are rendered in Python and written in one insert. A recipient whose stored address fails `validate_email` is skipped before anything is written and logged by customer id, never by address. The cursor moves past them, and they are not counted in `queued_count`.

## 4. Unsubscribe (public)

### 4.1 Describe / unsubscribe — `GET|POST /api/v1/notifications/unsubscribe/<token>/`

**Policy key(s):** `notifications.newsletter.unsubscribe_read` (GET, low), `notifications.newsletter.unsubscribe` (POST, medium)
**Access:** public; throttle `notifications_unsubscribe` 30/minute/IP. Parsers accept JSON, form (the RFC 8058 body `List-Unsubscribe=One-Click`) and multipart; the body is ignored.
**Response:** 200 `{ "list": "newsletter" }` with a message; GET changes nothing.
**Error codes:** `NOTIFICATIONS_UNSUBSCRIBE_INVALID` (400 — `signing.BadSignature`); `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** the token is `django.core.signing.dumps({"c": <customer id>}, salt=UNSUBSCRIBE_SALT)` — no expiry; verified against `SECRET_KEY` and `SECRET_KEY_FALLBACKS`. POST calls the registered newsletter audience's `unsubscribe()` (customers' `services.unsubscribe_newsletter`), which (under a row lock) turns `newsletter_opt_in` off, logs `consent_changed` with `via: "unsubscribe_link"`, the IP and the wording version, and cancels the customer's queued marketing mail. Unknown, deleted or already-unsubscribed customers get the same 200.

**Marketing headers:** `_headers` adds `List-Unsubscribe: <PUBLIC_API_BASE_URL/api/v1/notifications/unsubscribe/<token>/>` and `List-Unsubscribe-Post: List-Unsubscribe=One-Click` to every marketing message, and no `Auto-Submitted`. The body links the storefront page `STOREFRONT_BASE_URL/unsubscribe#token=<token>` instead.

## Error code reference

| Code | HTTP | Where |
|------|------|-------|
| `NOTIFICATIONS_EMAIL_NOT_RETRYABLE` | 409 | §2.1 |
| `NOTIFICATIONS_RECIPIENT_MISSING` | 400 | §2.2 |
| `NOTIFICATIONS_ANNOUNCEMENT_PRODUCTS_INVALID` | 400 | §3.1 |
| `NOTIFICATIONS_ANNOUNCEMENT_NOT_CANCELLABLE` | 409 | §3.3 |
| `NOTIFICATIONS_UNSUBSCRIBE_INVALID` | 400 | §4.1 |
