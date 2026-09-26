# API Documentation — Notifications

**Owner app:** `notifications`
**Version:** 1.1.0
**Status:** Active
**Created:** 2026-09-26
**Base prefix:** `/api/v1/notifications/`
**Auth:** Bearer staff access token AND `is_staff` on every endpoint (interim access pattern, `CLAUDE.md` §9.3). The test email additionally requires the superadmin tier (`core.permissions.require_superadmin`).
**Throttle:** project default (`UserRateThrottle` 1000/hour). No endpoint here is public.
**Access level:** Staff only; `admin/test-email/` superadmin only.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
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
**Query access pattern:** `selectors.list_emails` — one query, `Count("delivery_attempts")` annotated; filters on `status`/`next_attempt_at` use `idx_email_due`, date windows use `idx_email_created`. `recipient` is an `icontains` scan, acceptable at a 12-month retention.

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
**Business rules:** the row is locked (`select_for_update`), reset to `queued` with `next_attempt_at = now`, and an audit event `email_retried` is written. Security mail is never resent, because its secret would be stale: the person asks again and gets a fresh one. The stored rendering is resent unchanged — a retry does not re-render from current templates.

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

## Error code reference

| Code | HTTP | Where |
|------|------|-------|
| `NOTIFICATIONS_EMAIL_NOT_RETRYABLE` | 409 | §2.1 |
| `NOTIFICATIONS_RECIPIENT_MISSING` | 400 | §2.2 |
