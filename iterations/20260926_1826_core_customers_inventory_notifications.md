# Session 20260926_1826 — core, customers, inventory, notifications

Branch: `feature/product_announcements_20260926_1826`
Scope: Phase 5 of the email and recovery track (ROADMAP.md §17). Staff product announcements to newsletter subscribers, and the public one-click unsubscribe.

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

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- Staging and production now also require `PUBLIC_API_BASE_URL` (https).

## Customers

## 1. Module

- Name: Customers
- Base path: `/api/v1/customers/`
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

### Profile — `/api/v1/customers/me/`

**Use it when:** unchanged.
**Methods:**
- `PATCH /api/v1/customers/me/`
**Send (create/update):** unchanged
**Returns:** unchanged
**Notes:**
- Turning `newsletter_opt_in` off also cancels queued announcement email.
**Errors:**
- none new.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- None new.

## Inventory

## 1. Module

- Name: Inventory
- Base path: `/api/v1/inventory/`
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

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- None new.

## Notifications

## 1. Module

- Name: Notifications
- Base path: `/api/v1/notifications/`
- Auth: Bearer staff token (`is_staff`) on `admin/…`; `unsubscribe/<token>/` is public.

## 2. Conventions

- Response: `{ success, message, data, meta }`.
- Error: `{ success: false, error: { code, message, details }, meta }`.
- Auth failures: unchanged this session.
- Pagination: the announcement list, `page`/`page_size`, bare array with `meta.count/page/page_size/next/previous`.
- IDs: UUID.
- Times: ISO 8601 UTC.
- List/search/filter/order params: the announcement list has none; newest first.

## 3. Models

**Announcement** — `{ id, subject, intro, products:[ProductCard], status[enum], audience_size, queued_count, pending_count, sent_count, failed_count, cancelled_count, created_by_username?, created_at, completed_at?, cancelled_at? }`

**UnsubscribeResult** — `{ list }`

## 4. Enums

- `Announcement.status: queued | sending | completed | cancelled`

## 5. Dependency order

- An announcement needs 1–12 published products `(external module)`.
- An unsubscribe link comes from an announcement email.

**Start here:** `POST /api/v1/notifications/admin/announcements/`.

## 6. Endpoints

### Announcements — `/api/v1/notifications/admin/announcements/`

**Use it when:** the admin "Announce" action and the announcements progress list.
**Methods:**
- `GET /api/v1/notifications/admin/announcements/`
- `POST /api/v1/notifications/admin/announcements/`
- `GET /api/v1/notifications/admin/announcements/<id>/`
**Send (create/update):**
- create: `product_ids`, optional `subject`, `intro`
**Returns:** Announcement | list[Announcement]
**Notes:**
- The worker emails verified, newsletter-opted-in customers, 200 per cycle.
**Errors:**
- `NOTIFICATIONS_ANNOUNCEMENT_PRODUCTS_INVALID` (400) — `details.product_ids`.
- `NOT_FOUND` (404)

### Cancel an announcement — `/api/v1/notifications/admin/announcements/<id>/cancel/`

**Use it when:** "Stop sending".
**Methods:**
- `POST /api/v1/notifications/admin/announcements/<id>/cancel/`
**Send (create/update):** none
**Returns:** Announcement
**Errors:**
- `NOTIFICATIONS_ANNOUNCEMENT_NOT_CANCELLABLE` (409)

### Unsubscribe — `/api/v1/notifications/unsubscribe/<token>/`

**Use it when:** the storefront's `/unsubscribe` page, and mail providers' one-click button.
**Methods:**
- `GET /api/v1/notifications/unsubscribe/<token>/`
- `POST /api/v1/notifications/unsubscribe/<token>/`
**Send (create/update):** none
**Returns:** UnsubscribeResult
**Notes:**
- GET changes nothing; POST turns the newsletter off. The same answer for every valid link.
**Errors:**
- `NOTIFICATIONS_UNSUBSCRIBE_INVALID` (400)

### Retry — `/api/v1/notifications/admin/emails/<id>/retry/`

**Use it when:** unchanged.
**Methods:**
- `POST /api/v1/notifications/admin/emails/<id>/retry/`
**Send (create/update):** none
**Returns:** unchanged
**Notes:**
- An announcement email cannot be retried after its customer unsubscribed or its announcement was cancelled.
**Errors:**
- `NOTIFICATIONS_EMAIL_NOT_RETRYABLE` (409)

## 7. Flows

**Announce new products**
1. `POST /api/v1/notifications/admin/announcements/` → Announcement `{ id, audience_size }`.
   - `NOTIFICATIONS_ANNOUNCEMENT_PRODUCTS_INVALID` → deselect `details.product_ids`.
2. `GET /api/v1/notifications/admin/announcements/<id>/` until `completed` and `pending_count` is 0.

**Unsubscribe**
1. `/unsubscribe#token=<t>` → `GET /api/v1/notifications/unsubscribe/<t>/`.
2. `POST /api/v1/notifications/unsubscribe/<t>/` → UnsubscribeResult.

## 8. Gaps

- No scheduling, segments, test send or frequency cap for announcements.
