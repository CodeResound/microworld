# Session 20260926_1603 — core, notifications

Branch: `feature/notifications_outbox_20260926_1603`
Scope: Phase 1 of the email and recovery track (ROADMAP.md §17). The new `notifications` app (outbox, worker, staff delivery log), email settings in every environment, and the core inventory entry.

## Core

## 1. Module

- Name: `core`
- Base path: `/api/v1/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were added, changed, or retired this session. The app inventory gained `notifications` at `/api/v1/notifications/`.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- Staging and production now refuse to start without `EMAIL_HOST`, `DEFAULT_FROM_EMAIL`, `STOREFRONT_BASE_URL` and `ADMIN_PORTAL_BASE_URL` (https). A deployer needs these before the next deploy.

## Notifications

## 1. Module

- Name: Notifications
- Base path: `/api/v1/notifications/`
- Auth: Bearer staff access token with `is_staff`; the test email needs the superadmin tier.

## 2. Conventions

- Response: `{ success, message, data, meta }`.
- Error: `{ success: false, error: { code, message, details }, meta }`.
- Auth failures: `AUTHENTICATION_REQUIRED` (401), `AUTHENTICATION_FAILED` (401), `PERMISSION_DENIED` (403).
- Pagination: `page`, `page_size` (default 20, max 100); `data` is an array, `meta` is `{ count, page, page_size, next, previous }`.
- IDs: UUID.
- Times: ISO 8601 UTC.
- List/search/filter/order params:
  - `status`
  - `category`
  - `template`
  - `recipient` (substring)
  - `date_from`, `date_to` (Nepal-time days, inclusive)
  - `fiscal_year`
  - fixed order: newest first

## 3. Models

**EmailRow** — `{ id, category:[enum], template_key, to_email, subject, status:[enum], attempts, entity_type, entity_id, last_error, next_attempt_at, sent_at?, created_at }`
- No body is ever returned. A security row has an empty `subject`, and an empty `to_email` until sent.

**EmailDetail** — EmailRow plus `{ account_type?:[enum], account_id, expires_at?, delivery_attempts:[DeliveryAttempt] }`

**DeliveryAttempt** — `{ attempt_number, outcome:[enum], detail, created_at }`

## 4. Enums

- `EmailRow.category: security | transactional | marketing`
- `EmailRow.status: queued | sending | sent | failed | cancelled`
- `EmailDetail.account_type: staff | customer`
- `DeliveryAttempt.outcome: sent | retry | failed | skipped`

## 5. Dependency order

- A delivery-log row needs a queued message (from another module or the test email).
- A retry needs a `failed`, non-security row.
- The test email needs a superadmin with an email address `(external module)`.

**Start here:** `POST /api/v1/notifications/admin/test-email/`.

## 6. Endpoints

### Delivery log — `/api/v1/notifications/admin/emails/`

**Use it when:** the admin delivery-log screen; answering "I never got the email".
**Methods:**
- `GET /api/v1/notifications/admin/emails/`
- `GET /api/v1/notifications/admin/emails/<id>/`
**Send (create/update):** none
**Returns:** list[EmailRow] | EmailDetail
**Notes:**
- `sent` means the relay accepted it; bounces are not tracked.
- Rows are kept 12 months.
**Errors:**
- `VALIDATION_ERROR` (400) — a bad filter; one key per parameter in `error.details`.
- `NOT_FOUND` (404) — unknown id.

### Retry — `/api/v1/notifications/admin/emails/<id>/retry/`

**Use it when:** a transactional or marketing message ended `failed` and should be resent.
**Methods:**
- `POST /api/v1/notifications/admin/emails/<id>/retry/`
**Send (create/update):** none
**Returns:** EmailDetail (`status: "queued"`, `attempts: 0`)
**Notes:**
- Audited. Security messages are never resent.
**Errors:**
- `NOTIFICATIONS_EMAIL_NOT_RETRYABLE` (409) — not failed, or a security message.
- `NOT_FOUND` (404) — unknown id.

### Test email — `/api/v1/notifications/admin/test-email/`

**Use it when:** the superadmin mail-settings screen, proving SMTP works.
**Methods:**
- `POST /api/v1/notifications/admin/test-email/`
**Send (create/update):** none
**Returns:** EmailRow (HTTP 202)
**Notes:**
- Always sent to the caller's own account address. Audited. Sent by the worker, not inline.
**Errors:**
- `NOTIFICATIONS_RECIPIENT_MISSING` (400) — the superadmin has no email.
- `PERMISSION_DENIED` (403) — not a superadmin.

## 7. Flows

**Prove the mail configuration**
1. `POST /api/v1/notifications/admin/test-email/` → EmailRow `{ id, status: "queued" }`.
   - `NOTIFICATIONS_RECIPIENT_MISSING` → set the superadmin's email first.
2. `GET /api/v1/notifications/admin/emails/<id>/` until it leaves `queued`.
   - Still `queued` with no attempts → the worker is not running.
   - `retry` attempt or `failed` → show `delivery_attempts[].detail`.

**Investigate a non-delivery**
1. `GET /api/v1/notifications/admin/emails/?recipient=<part>` → rows.
2. `GET /api/v1/notifications/admin/emails/<id>/` → attempts.
3. `POST /api/v1/notifications/admin/emails/<id>/retry/` for a failed, non-security row.
   - `NOTIFICATIONS_EMAIL_NOT_RETRYABLE` → the person requests a new link or code.

## 8. Gaps

- Bounces and a suppression list are not tracked.
- Any `is_staff` account reads the whole log, including customer addresses.
- Announcements and unsubscribe are not built yet (a later phase).
