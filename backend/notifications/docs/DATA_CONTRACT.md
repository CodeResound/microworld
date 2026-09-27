# Data Contract — Notifications

**Owner app:** `notifications`
**Version:** 1.2.1
**Status:** Active
**Created:** 2026-09-26
**Purpose:** The one outbound email channel. Owns the outbox (`OutboundEmail`), its append-only delivery log (`DeliveryAttempt`), and the non-revealing recovery-request queue (`RecoveryRequest`). Other apps queue mail through its services; none of them talk to a mail server or own a template.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.2.1 | 2026-09-27 | AI (Claude Opus 5.5) | §4 Cross-App Dependencies: the audience and unsubscribe go through the registered newsletter-audience provider, the product snapshot through `inventory.services.published_product_cards` (no import of customers or of inventory's serializers). No schema change |
| 1.2.0 | 2026-09-27 | AI (Claude Opus 5.5) | §1 Indexes: `idx_email_entity` (`entity_type`, `entity_id`, `status`), migration `notifications.0003_outboundemail_entity_index`. §1 lifecycle: a worker records its outcome only while the row still carries its own claim (`claimed_at`), so a row requeued and re-claimed during a slow send stays with the new claimant |
| 1.1.1 | 2026-09-27 | AI (Claude Opus 5.5) | §1 lifecycle: a row cancelled while being sent stays cancelled; a stopping worker returns its unsent claims to `queued`; the claim query sorts by category priority. No schema change |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | `Announcement` (§4, migration `0002_announcements`); `OutboundEmail.context` also holds a marketing row's `list_unsubscribe` URL |
| 1.0.0 | 2026-09-26 | AI (Claude Opus 5.5) | Initial contract (concepts/notifications.txt, ROADMAP.md §17 Phase 1). Migration `notifications.0001_initial` |

---

## Deliberate Deviations

- **Security rows store no body.** A `security` message holds only its purpose, the account, and non-secret context. The worker calls the renderer registered for that purpose at send time; the renderer creates the token or code, stores only its hash in its own app, and returns the message in memory. This is why `subject`, `body_text`, `body_html` and `to_email` are blank on a queued security row, and stay blank (except `to_email`) after sending.
- **`account_id` is a string, not a foreign key.** A message can belong to a staff user (`authenticate.User`, integer id) or a customer (`customers.Customer`, integer id); a string with `account_type` avoids two nullable FKs and an import of either app's models.

---

## 1. OutboundEmail

**Purpose:** One message to one recipient.
**Table:** `notifications_outboundemail`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|-------------|
| id | UUID | — | No | Yes | Primary key |
| category | CharField(15) | Yes | No | No | `EmailCategory` |
| template_key | CharField(80) | Yes | No | No | Template folder under `notifications/templates/notifications/email/`; for security rows, the purpose |
| purpose | CharField(60), blank | No | No | No | Security renderer key; blank otherwise |
| to_email | EmailField, blank | No | No | No | Recipient. Blank on a security row until sent |
| account_type | CharField(10), blank | No | No | No | `AccountType`, or blank for mail tied to no account |
| account_id | CharField(64), blank | No | No | No | The account's id as a string |
| subject | CharField(255), blank | No | No | No | One line; blank on security rows |
| body_text / body_html | TextField, blank | No | No | No | Rendered at queue time; blank on security rows. Never served over the API |
| context | JSONField | No | No | No | Non-secret parameters used at send time: a security row's renderer input, or a marketing row's `list_unsubscribe` URL (the same signed unsubscribe link its body carries). Never a login, reset or verification secret |
| entity_type / entity_id | CharField(40/64), blank | No | No | No | What the message is about, e.g. `order` + id |
| idempotency_key | CharField(200) | Yes | No | No | **Unique.** A repeat insert is a no-op |
| status | CharField(10) | — | No | No | `EmailStatus`, default `queued` |
| attempts | PositiveSmallInteger | — | No | No | Tries so far |
| next_attempt_at | DateTimeField | Yes | No | No | When the worker may next claim it |
| claimed_at | DateTimeField | No | Yes | No | Set when a worker claims it |
| sent_at | DateTimeField | No | Yes | No | Set on success |
| expires_at | DateTimeField | No | Yes | No | Security rows: cancelled, never sent, after this |
| last_error | CharField(255), blank | No | No | No | Sanitized: an exception class and SMTP code, never a body |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**`category` choices:** `security` | `transactional` | `marketing`
**`status` choices:** `queued` | `sending` | `sent` | `failed` | `cancelled`
**`account_type` choices:** `staff` | `customer`

**Validation Rules:**
- `to_email` passes Django's `validate_email` at queue time; it must come from an account record, never request input.
- `queue_email` refuses the `security` category; `queue_security_email` refuses a purpose with no registered renderer.
- The subject is collapsed to one line, so no template can add a header.

**Indexes:**
- `idx_email_due` (`status`, `next_attempt_at`) — the worker's claim query. It narrows the scan to `queued` rows; the claim then sorts the due rows by category (`security`, `transactional`, `marketing`) and `next_attempt_at`.
- `idx_email_account` (`account_type`, `account_id`, `category`) — the per-recipient security cap and the account-scoped cancel.
- `idx_email_created` (`created_at`) — delivery-log date windows and pruning.
- `idx_email_entity` (`entity_type`, `entity_id`, `status`) — rows about one record: an announcement's delivery counts (`attach_delivery_counts`, on every announcement list and detail read, grouped by `status`) and cancelling its queued mail (`cancel_announcement`). Without it both scanned the whole 12-month outbox.

**Lifecycle:** `queued` → `sending` (claimed) → `sent`; or → `queued` again with a later `next_attempt_at` (retry at 1 min, 5 min, 30 min, 2 h, 6 h); or → `failed` (permanent refusal, sixth failure, or any security failure); or → `cancelled` (expired, cap reached, renderer declined, deleted recipient, account event). A row stuck in `sending` for 10 minutes returns to `queued`. A worker that is stopped returns the rows it claimed but did not reach to `queued` at once. A row cancelled while the worker was sending it stays `cancelled`: the worker never overwrites it, though its `DeliveryAttempt` is still recorded (with `row was cancelled` in `detail`). Likewise a row whose send outlasted the 10 minutes, was returned to `queued` and was claimed again (a new `claimed_at`) belongs to the new claim: the first worker records only its `DeliveryAttempt` (`row was re-claimed` in `detail`).

**Soft Delete:** N/A — the delivery log is kept 12 months, then finished rows are hard-deleted by `prune_email_log`. Queued rows are never pruned.

**Example (transactional, as served by the detail endpoint):**
```json
{ "id": "0b8f2c4e-6a1d-4f3b-9e27-5c8d1a2b3c4d", "category": "transactional", "template_key": "system_test", "to_email": "owner@example.com", "subject": "Test email from Microworld", "status": "sent", "attempts": 1, "entity_type": "", "entity_id": "", "last_error": "", "next_attempt_at": "2026-09-26T10:00:00Z", "sent_at": "2026-09-26T10:00:03Z", "created_at": "2026-09-26T10:00:00Z", "account_type": "staff", "account_id": "1", "expires_at": null, "delivery_attempts": [ { "attempt_number": 1, "outcome": "sent", "detail": "", "created_at": "2026-09-26T10:00:03Z" } ] }
```

**Cross-App Dependencies:** none at the model level. Callers (authenticate, customers, orders) reach it through `services.queue_email` / `queue_security_email` / `record_recovery_request` / `cancel_queued_for_account` and register renderers and resolvers in `notifications.handlers`.

## 2. DeliveryAttempt

**Purpose:** Append-only record of one try at sending one message.
**Table:** `notifications_deliveryattempt`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|-------------|
| id | UUID | — | No | Yes | |
| email | FK → OutboundEmail (CASCADE) | Yes | No | No | `related_name="delivery_attempts"` |
| attempt_number | PositiveSmallInteger | Yes | No | No | 1-based |
| outcome | CharField(10) | Yes | No | No | `AttemptOutcome` |
| detail | CharField(255), blank | No | No | No | Sanitized reason |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**`outcome` choices:** `sent` | `retry` | `failed` | `skipped`

**Validation Rules:** written only by `services.deliver`; never updated.

**Soft Delete:** N/A — deleted with its message by the 12-month prune.

**Example:**
```json
{ "attempt_number": 2, "outcome": "retry", "detail": "SMTPServerDisconnected", "created_at": "2026-09-26T10:01:04Z" }
```

## 3. RecoveryRequest

**Purpose:** Records a password-reset, resend or registration request identically whether or not the identifier belongs to an account. The request path inserts this row and answers 202; the worker resolves it through the resolver registered for `kind`, which may queue a security email or do nothing.
**Table:** `notifications_recoveryrequest`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|-------------|
| id | UUID | — | No | Yes | |
| kind | CharField(40) | Yes | No | No | Resolver key, e.g. a reset kind registered by authenticate or customers |
| identifier | CharField(254), blank | No | No | No | The normalized (trimmed, lowercased) identifier. **Cleared when resolved** |
| identifier_hmac | CharField(64) | Yes | No | No | HMAC-SHA256 of the normalized identifier under `SECRET_KEY`; kept for audit |
| ip_address | GenericIPAddress | No | Yes | No | Requester IP |
| status | CharField(10) | — | No | No | `RecoveryStatus`, default `pending` |
| resolved_at | DateTimeField | No | Yes | No | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**`status` choices:** `pending` | `resolved`

**Indexes:** `identifier_hmac` (`db_index`) for audit lookups; `idx_recovery_pending` (`status`, `created_at`) for the worker.

**Soft Delete:** N/A — resolved rows are hard-deleted by `prune_email_log` after 12 months.

**Example (after resolution):**
```json
{ "kind": "customer.password_reset", "identifier": "", "identifier_hmac": "9f2c…", "ip_address": "10.0.0.1", "status": "resolved" }
```

---

## 4. Announcement

**Purpose:** A staff request to email a set of published products to newsletter subscribers — the only marketing mail. The worker expands the audience into `OutboundEmail` rows (`entity_type="announcement"`, `entity_id=<id>`).
**Table:** `notifications_announcement`
**`status` choices:** `queued`, `sending`, `completed`, `cancelled`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|-------------|
| id | UUID | — | No | Yes | Primary key |
| created_by | FK → `AUTH_USER_MODEL` (SET_NULL) | No | Yes | No | The staff account that announced |
| subject | CharField(120) | Yes | No | No | One line; defaults to "New at <store name>" |
| intro | TextField, blank | No | No | No | Plain text, ≤ 1000, normalized; escaped in the email |
| products | JSONField (list) | Yes | No | Yes | Snapshot of inventory ProductCards at creation |
| status | CharField(10) | — | No | No | Choices above; default `queued` |
| audience_size | PositiveInteger | — | No | Yes | Qualifying customers at creation |
| queued_count | PositiveInteger | — | No | Yes | Outbox rows created so far |
| cursor | CharField(64), blank | No | No | Yes | Last customer primary key reached by the fan-out |
| completed_at / cancelled_at | DateTimeField | No | Yes | Yes | |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** 1–12 products, each published at creation; a cancelled announcement is never expanded further; `cursor` only moves forward.

**Indexes:** `idx_announcement_status` (`status`, `created_at`) — the worker's live-announcement scan.

**Soft Delete:** N/A — announcements are kept as the record of what was sent; their outbox rows follow the 12-month delivery-log retention.

**Example:**
```json
{ "subject": "New laptops", "status": "sending", "audience_size": 540, "queued_count": 400, "products": [ { "name": "Zephyrus G14", "slug": "zephyrus-g14", "price": "250000.00" } ] }
```

**Cross-App Dependencies:** FK to the user model (`authenticate.User`, SET_NULL); reads the audience, and unsubscribes, through the newsletter-audience provider the customers app registers at start-up (`handlers.register_newsletter_audience`; this app never imports customers, and a missing provider raises `ImproperlyConfigured`); the `products` snapshot comes from `inventory.services.published_product_cards`.

## Retention

`prune_email_log` (daily) deletes `sent`/`failed`/`cancelled` messages and resolved recovery requests older than 365 days (`--days`). Queued and sending rows are never pruned.
