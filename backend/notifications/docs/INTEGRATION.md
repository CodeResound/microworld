# Integration — Notifications

**Owner app:** `notifications`
**Version:** 1.1.0
**Status:** Active
**Created:** 2026-09-26

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | The test email needs a verified superadmin address |
| 1.0.0 | 2026-09-26 | AI (Claude Opus 5.5) | Initial integration contract — 4 staff endpoints: the delivery log (list, detail), retry of a failed message, and the superadmin test email |

---

## 1. Module

- **Name:** Notifications — the store's one outbound email channel. Other modules queue messages (account security, order updates, product announcements) into a database outbox; a separate worker process sends them through SMTP and records every attempt. Over HTTP this module exposes only the **staff delivery log** ("did we actually send it?") and a superadmin test email for proving the mail configuration. Customer-facing mail flows (verify, reset, login codes, order emails, unsubscribe) are triggered through the customers, authenticate and orders modules' own endpoints.
- **Base path:** `/api/v1/notifications/`
- **Auth:** every endpoint needs a Bearer **staff** access token with administrator authority (`is_staff`), issued by the authenticate module. `admin/test-email/` additionally needs the superadmin tier.
- **Status:** active

## 2. Requires

| Depends on | Kind | Why | What breaks without it |
|------------|------|-----|------------------------|
| `core` | framework | Response envelope, pagination, the date-window and fiscal-year filter parsing, the superadmin check | Responses lose their shape; the log's date filters and the test email's tier check stop working |
| `authenticate` | framework | Supplies the staff request user for the `is_staff` gate, and the superadmin's own verified email address as the test recipient | Every endpoint returns 401/403; the test email has no recipient |
| `audit` | service call | Retry and test-email actions each emit one central audit event through the audit module's `record_event` service, inside the write transaction | Those two actions fail outright |
| `company` | selector call | Every email's layout carries the store name from the company profile | Rendering falls back to "Microworld" only when no profile exists; a failing company read fails the queueing call |
| SMTP relay | external | The worker delivers through the relay configured by the operator (`EMAIL_HOST` and credentials) | Messages stay `queued`, then retry and end `failed`; nothing reaches an inbox |

**Consumed by (inbound):** authenticate and customers queue security mail and register the per-purpose renderers that create its links and codes; orders queues transactional order and payment emails (template `order_update`). No other module calls this one over HTTP.

## 3. Conventions

- **Response:** project envelope — `{ success: true, message, data, meta }`. `message` is `"Requeued."` on retry, `"Test email queued."` on the test email, and an empty string on reads.
- **Error:** `{ success: false, error: { code, message, details }, meta }`; `details` carries one key per invalid query parameter on a validation failure.

```json
{ "success": false, "error": { "code": "NOTIFICATIONS_EMAIL_NOT_RETRYABLE", "message": "Only a failed transactional or marketing email can be retried.", "details": {} }, "meta": {} }
```

- **Auth failures:** `AUTHENTICATION_REQUIRED` (401) — no token; `AUTHENTICATION_FAILED` (401) — bad or expired token, revoked session, or a customer token; `PERMISSION_DENIED` (403) — not an administrator, or not a superadmin on the test email.
- **Pagination:** the delivery log only. `?page=` and `?page_size=` (default 20, max 100); `data` is a bare array and `meta` is `{ count, page, page_size, next, previous }` with absolute `next`/`previous` URLs or `null`.

```json
{ "success": true, "message": "", "data": [ { "id": "0b8f2c4e-6a1d-4f3b-9e27-5c8d1a2b3c4d", "category": "transactional", "template_key": "system_test", "to_email": "owner@example.com", "subject": "Test email from Microworld", "status": "queued", "attempts": 0, "entity_type": "", "entity_id": "", "last_error": "", "next_attempt_at": "2026-09-26T10:00:00Z", "sent_at": null, "created_at": "2026-09-26T10:00:00Z" } ], "meta": { "count": 1, "page": 1, "page_size": 20, "next": null, "previous": null } }
```

- **Throttling:** the project default for authenticated callers (1000/hour). A trip returns `RATE_LIMIT_EXCEEDED` (429) with `Retry-After`.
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

### Worked examples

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

Status meanings: `queued` — waiting for the worker (or for its next retry time); `sending` — claimed by the worker now; `sent` — the relay accepted it (not proof of inbox delivery); `failed` — the relay refused it permanently, or six tries failed, or a security send failed once; `cancelled` — not sent on purpose (expired, recipient cap reached, account changed or deleted).

## 6. Dependency order

- A delivery-log row needs another module (or the test email) to have queued a message
- A retry needs a row in `failed` status that is not `security`
- The test email needs a superadmin account with a verified email address `(authenticate module)`
- Actual sending needs the operator to run the worker and configure SMTP (outside the API)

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
- `NOTIFICATIONS_EMAIL_NOT_RETRYABLE` (409) — not `failed`, or a security message.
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

## 9. Gaps

- **Bounces are not tracked.** `sent` means the relay accepted the message; a later bounce or spam-folder placement is invisible here.
- **No body preview.** Staff cannot see what a message said. This is deliberate for security mail and a simplicity choice for the rest.
- **Retry resends stored content.** A message rendered before a template fix is resent as it was.
- **No per-recipient suppression list.** Addresses that hard-bounce are not suppressed automatically.
- **Staff vs. Admin is not distinguishable.** Any `is_staff` account reads the whole log, including customer addresses. Resolves when views enforce permission keys.
- **Announcements and unsubscribe are not built yet.** The `marketing` category exists; the announcement and one-click unsubscribe endpoints ship in a later phase (ROADMAP.md §17).
