# FLOWS — Notifications

**Owner app:** `notifications`
**Updated:** 2026-09-26
**Purpose:** The user-flow binding layer for the notifications app — connects the product intent in
`concepts/notifications.txt` to the callable endpoints in `backend/notifications/docs/INTEGRATION.md`.
Authored and updated by the backend author in the same commit as any endpoint change (CLAUDE.md §36).

> **Most email is not triggered here.** Customers and staff cause mail through other apps' endpoints —
> registering, resetting a password, placing an order. Those flows live in the owning app's flow file
> and name the email as a side effect. This file covers only the staff screens this app owns: the
> delivery log and the mail-settings test. Announcements and unsubscribe join it in a later phase
> (ROADMAP.md §17).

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

---

## Endpoint coverage

| `permission_key` | `METHOD /path` | Used by flow(s) | Notes |
|------------------|----------------|-----------------|-------|
| `notifications.outbound_email.list` | `GET /api/v1/notifications/admin/emails/` | Investigate a non-delivery | Paginated; metadata only |
| `notifications.outbound_email.read` | `GET /api/v1/notifications/admin/emails/<id>/` | Prove the mail configuration; Investigate a non-delivery | Adds the attempt history |
| `notifications.outbound_email.retry` | `POST /api/v1/notifications/admin/emails/<id>/retry/` | Investigate a non-delivery | Failed, non-security rows only; audited |
| `notifications.outbound_email.send_test` | `POST /api/v1/notifications/admin/test-email/` | Prove the mail configuration | Superadmin only; 202 |

## Cross-app dependencies

- **This app references (outbound):**
  - **audit** — retry and test-email actions each emit one audit event **(cross-app: audit)**.
  - **authenticate** — the staff token, and the superadmin's own address as the test recipient **(cross-app: authenticate)**.
- **Referenced by other apps (inbound):** authenticate, customers and orders queue mail server-side as a
  side effect of their own endpoints; their flow files name it. None call these endpoints.

When an endpoint here is added, changed, or deprecated, grep `concepts/*_flows.md` for its
`permission_key` and update every referencing flow in the same commit (the CLAUDE.md §36 ripple rule).

## Open questions

- None blocking. Bounce tracking and a suppression list are later options.
