# FLOWS — Notifications

**Owner app:** `notifications`
**Updated:** 2026-09-27
**Purpose:** The user-flow binding layer for the notifications app — connects the product intent in
`concepts/notifications.txt` to the callable endpoints in `backend/notifications/docs/INTEGRATION.md`.
Authored and updated by the backend author in the same commit as any endpoint change (CLAUDE.md §36).

> **Most email is not triggered here.** Customers and staff cause mail through other apps' endpoints —
> registering, resetting a password, placing an order. Those flows live in the owning app's flow file
> and name the email as a side effect. This file covers the screens this app owns: the delivery log,
> the mail-settings test, product announcements, and the storefront's unsubscribe page.

---

## Flow: Prove the mail configuration

- **Actor:** Superadmin
- **Goal:** Confirm that the store can actually send email after SMTP credentials are set or changed.
- **Entry point:** Admin / Mail settings

**Steps:**

1. **Admin / Mail settings** — "Send a test email to me" →
   `POST /api/v1/notifications/admin/test-email/` (`notifications.outbound_email.send_test`)
   - **Requires state:** a superadmin token; the superadmin's account has a verified email address.
   - **Side effects:** one message queued to the caller's own address; one audit event **(cross-app: audit)**. Answers 202 at once — sending happens in the worker.
   - *Failure — `NOTIFICATIONS_RECIPIENT_MISSING`:* link to My details to add and verify an email **(cross-app: authenticate)**.
   - *Failure — `PERMISSION_DENIED`:* an admin opened a superadmin screen — hide the button for admins.
2. **Admin / Mail settings** — poll the new message every few seconds until it leaves `queued` →
   `GET /api/v1/notifications/admin/emails/<id>/` (`notifications.outbound_email.read`)
   - **Requires state:** the id from step 1.
   - **Side effects:** none.
   - *Outcome — `sent`:* show "Mail is working".
   - *Outcome — still `queued` with no attempts after ~30 s:* show "The email worker is not running" — an operator problem, not a settings one.
   - *Outcome — a `retry` attempt, or `failed`:* show the attempt's `detail` (the relay's error class and code) for the operator.

## Flow: Investigate a non-delivery

- **Actor:** Admin
- **Goal:** Answer "I never got the email" and resend when it makes sense.
- **Entry point:** Admin / Delivery log

**Steps:**

1. **Admin / Delivery log** — filter by recipient, template, category, status and date →
   `GET /api/v1/notifications/admin/emails/` (`notifications.outbound_email.list`)
   - **Requires state:** an administrator token.
   - **Side effects:** none.
   - *Failure — `VALIDATION_ERROR`:* highlight the filter named in `error.details`.
2. **Admin / Delivery log** — expand a row to its attempts →
   `GET /api/v1/notifications/admin/emails/<id>/` (`notifications.outbound_email.read`)
   - **Requires state:** a row id from step 1.
   - **Side effects:** none. Security rows never show a subject or content.
3. **Admin / Delivery log** — "Retry" on a failed, non-security row →
   `POST /api/v1/notifications/admin/emails/<id>/retry/` (`notifications.outbound_email.retry`)
   - **Requires state:** the row is `failed` and its category is not `security`. Show the button only then.
   - **Side effects:** the row returns to `queued`; one audit event **(cross-app: audit)**.
   - *Failure — `NOTIFICATIONS_EMAIL_NOT_RETRYABLE`:* for a security message, tell staff to have the person request a new link or code.

## Flow: Announce new products

- **Actor:** Admin
- **Goal:** Tell newsletter subscribers about products that just arrived.
- **Entry point:** Admin / Products (select rows → "Announce") and Admin / Announcements

**Steps:**

1. **Admin / Products** — select 1–12 published products, "Announce", optional subject and intro, then confirm →
   `POST /api/v1/notifications/admin/announcements/` (`notifications.announcement.create`)
   - **Requires state:** an administrator token; every product published **(cross-app: inventory)**.
   - **Side effects:** an audit event **(cross-app: audit)**; the worker emails every verified, newsletter-opted-in customer **(cross-app: customers)** at the store's send rate. A few hundred subscribers take minutes and thousands take hours, and account and order mail always goes first. A customer whose stored address is not a valid email is skipped. Show `audience_size` ("will reach N subscribers") on the confirmation.
   - *Failure — `NOTIFICATIONS_ANNOUNCEMENT_PRODUCTS_INVALID`:* deselect the products in `details.product_ids` (not published) and retry.
2. **Admin / Announcements** — list with progress, open one →
   `GET /api/v1/notifications/admin/announcements/` (`notifications.announcement.list`), `GET /api/v1/notifications/admin/announcements/<id>/` (`notifications.announcement.read`)
   - **Side effects:** none. Poll the detail while `status` is `queued`/`sending` or `pending_count` > 0.
3. **Admin / Announcements** — "Stop sending" →
   `POST /api/v1/notifications/admin/announcements/<id>/cancel/` (`notifications.announcement.cancel`)
   - **Side effects:** waiting emails are cancelled; audit event **(cross-app: audit)**.
   - *Failure — `NOTIFICATIONS_ANNOUNCEMENT_NOT_CANCELLABLE`:* it already went out — hide the button.

## Flow: Unsubscribe from product news

- **Actor:** Customer (signed in or not), or their mail provider
- **Goal:** Stop announcement emails with one click.
- **Entry point:** the email footer → Store / Unsubscribe (`/unsubscribe#token=…`); or the mail app's own "Unsubscribe" button

**Steps:**

1. **Store / Unsubscribe** — read and clear the fragment; check the link →
   `GET /api/v1/notifications/unsubscribe/<token>/` (`notifications.newsletter.unsubscribe_read`)
   - **Side effects:** none — a link scanner opening the page changes nothing.
   - *Failure — `NOTIFICATIONS_UNSUBSCRIBE_INVALID`:* "this link is broken — you can change email preferences in your account" (customers module).
2. **Store / Unsubscribe** — the confirm button →
   `POST /api/v1/notifications/unsubscribe/<token>/` (`notifications.newsletter.unsubscribe`)
   - **Side effects:** the newsletter is off, recorded in the customer's consent history, and queued announcement email is cancelled **(cross-app: customers)**. Order and account emails continue. Say so on the page.
   - A mail provider's one-click button calls this same POST directly (RFC 8058); no page is involved.

---

## Endpoint coverage

| `permission_key` | `METHOD /path` | Used by flow(s) | Notes |
|------------------|----------------|-----------------|-------|
| `notifications.outbound_email.list` | `GET /api/v1/notifications/admin/emails/` | Investigate a non-delivery | Paginated; metadata only |
| `notifications.outbound_email.read` | `GET /api/v1/notifications/admin/emails/<id>/` | Prove the mail configuration; Investigate a non-delivery | Adds the attempt history |
| `notifications.outbound_email.retry` | `POST /api/v1/notifications/admin/emails/<id>/retry/` | Investigate a non-delivery | Failed, non-security rows only; audited |
| `notifications.outbound_email.send_test` | `POST /api/v1/notifications/admin/test-email/` | Prove the mail configuration | Superadmin only; 202 |
| `notifications.announcement.list` | `GET /api/v1/notifications/admin/announcements/` | Announce new products | Paginated; counts |
| `notifications.announcement.create` | `POST /api/v1/notifications/admin/announcements/` | Announce new products | Published products only; audited |
| `notifications.announcement.read` | `GET /api/v1/notifications/admin/announcements/<id>/` | Announce new products | Progress |
| `notifications.announcement.cancel` | `POST /api/v1/notifications/admin/announcements/<id>/cancel/` | Announce new products | Stops waiting emails |
| `notifications.newsletter.unsubscribe_read` | `GET /api/v1/notifications/unsubscribe/<token>/` | Unsubscribe from product news | PUBLIC; changes nothing |
| `notifications.newsletter.unsubscribe` | `POST /api/v1/notifications/unsubscribe/<token>/` | Unsubscribe from product news | PUBLIC; one-click (RFC 8058) |

## Cross-app dependencies

- **This app references (outbound):**
  - **audit** — retry and test-email actions each emit one audit event **(cross-app: audit)**.
  - **authenticate** — the staff token, and the superadmin's own address as the test recipient **(cross-app: authenticate)**.
  - **inventory** — announced products are checked as published and snapshotted **(cross-app: inventory)**.
  - **customers** — the announcement audience and the consent change on unsubscribe **(cross-app: customers)**.
- **Referenced by other apps (inbound):** authenticate, customers and orders queue mail server-side as a
  side effect of their own endpoints; their flow files name it. None call these endpoints.

When an endpoint here is added, changed, or deprecated, grep `concepts/*_flows.md` for its
`permission_key` and update every referencing flow in the same commit (the CLAUDE.md §36 ripple rule).

## Open questions

- None blocking. Bounce tracking, a suppression list, announcement scheduling, audience segments and a test send are later options.
