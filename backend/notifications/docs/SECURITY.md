# Security — Notifications

**Owner app:** `notifications`
**Version:** 1.4.0
**Status:** Active
**Created:** 2026-09-26

This document is required per project rulebook §19 because `notifications` makes its own security-relevant decisions: it carries one-time secrets to people's inboxes, holds SMTP credentials, and is the place an attacker would try to enumerate accounts or flood a mailbox.

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.4.0 | 2026-12-09 | AI (Claude Opus 5.5) | §5 SMTP is optional: without `EMAIL_HOST` delivery is off and nothing is claimed (owner decision 2026-12-09) |
| 1.3.0 | 2026-09-27 | AI (Claude Opus 5.5) | §7 a worker records its outcome only under its own claim (`claimed_at`); §6 a refused address is not repeated in the error message |
| 1.2.0 | 2026-09-27 | AI (Claude Opus 5.5) | §7 delivery guarantees corrected (SKIP LOCKED prevents simultaneous claims, not every duplicate send); security mail is claimed first; a cancel during a send stands; a stopping worker releases its claims |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | §8 marketing mail and one-click unsubscribe (ROADMAP.md §17 Phase 5) |
| 1.0.0 | 2026-09-26 | AI (Claude Opus 5.5) | Initial security decisions for the email outbox (ROADMAP.md §17 Phase 1; adversarial review folded into the plan) |

---

## §1 Security mail never stores a live secret

A `security` row names only the purpose, the account, and non-secret context. `queue_security_email` stores no subject and no body. At send time the worker calls the renderer the owning app registered for that purpose (`handlers.register_security_renderer`). The renderer creates the token or code, stores only its hash in its own tables, and returns the rendered message in memory. The worker sends it and keeps nothing but the recipient address and the attempt outcome.

Consequences:
- A database read, a replica, or a backup never contains a usable reset link, verification link or login code.
- A failed security send is never retried (not by backoff, not by the staff retry endpoint): a retry would need the secret again, and the person should simply ask again.
- A security row not sent before `expires_at` (30 minutes by default) is cancelled, never sent late.
- At send time the renderer re-checks the account (active, address unchanged) and may return `None`, which cancels the row.

## §2 No enumeration through recovery requests

Password-reset, resend and registration requests are recorded by `record_recovery_request` as a `RecoveryRequest` row for **every** identifier, known or not. The request path does only that insert and answers 202, so neither its body nor its timing depends on whether an account exists. The worker resolves the row through the resolver registered for its `kind`, which decides whether any mail goes out. The plain identifier is cleared on resolution; only an HMAC under `SECRET_KEY` stays, because people sometimes type a password into that field.

Throttles on those endpoints (owned by the calling apps) run before any lookup, and per-account limits never surface as a 429.

## §3 Anti mail-bombing

The worker sends at most 5 security messages per recipient account per rolling hour (`SECURITY_CAP_PER_HOUR`). The excess is cancelled with `recipient security cap reached` in the log; the requester sees no difference. `EMAIL_SEND_RATE_PER_MINUTE` (default 60) caps the whole worker, protecting the relay's reputation and quota.

## §4 Header and content injection

- Recipients come from account records only, validated by `validate_email` at queue time (a CR/LF-bearing address is refused) and by Django's header check at send time.
- Subjects are fixed template strings collapsed to one line; they never include user-supplied names.
- HTML bodies are rendered with Django autoescaping on. Plain-text bodies are rendered with autoescaping off, since they are not HTML. No template marks user text `|safe`.
- Links are built only from `STOREFRONT_BASE_URL` and `ADMIN_PORTAL_BASE_URL`, never from a request's `Host`. Staging and production refuse to start unless both are `https://`.
- Addresses ending in `@invalid` (anonymized deleted customers) are never mailed.

## §5 Credentials and transport

- SMTP credentials are read from the environment into `MAILERS['default']`. Only the worker process sends mail, so only its environment needs them; the web process can run without the password.
- Staging and production use Django's SMTP backend when `EMAIL_HOST` is set, and then fail closed on a missing `DEFAULT_FROM_EMAIL`. Without `EMAIL_HOST` delivery is off (owner decision 2026-12-09): the mailer is Django's dummy backend and `claim_due` claims nothing, so mail is never printed to a log, never marked `sent`, and never handed to a default relay. `EMAIL_USE_TLS` defaults to on.
- The legacy SMTP password leaked in the old repository (`LEGACY_ANALYSIS.md` §1) must be rotated before any live credential is configured.
- The superadmin test email goes through the outbox, only to the caller's own account address.

## §6 What is never logged or served

- Never logged: bodies, tokens, codes, links (§17). `last_error` and `DeliveryAttempt.detail` hold only an exception class and SMTP code. A refused recipient address is not repeated in the `UndeliverableAddressError` message, so it cannot reach a log or traceback that records the exception.
- Never served: `body_text` and `body_html` are in no serializer. The Django admin is read-only and excludes bodies and the recovery identifier.
- Audit events for staff actions (`email_retried`, `test_email_queued`) record the actor and the recipient, never content.

## §7 Delivery guarantees

Delivery is at-least-once. A worker that crashes after the relay accepted a message but before the status update leaves the row in `sending`; after 10 minutes it is requeued and may be sent again. Rows are claimed with `SELECT … FOR UPDATE SKIP LOCKED`, so two workers never claim the same row at the same moment (`tests/test_transaction_safety.py`, PostgreSQL-only). That is not exactly-once: a worker still holding a row after 10 minutes (for example, a batch of slow SMTP timeouts) can lose it to `requeue_stuck`, and a second worker may then send it too. The first worker's result is then logged as an attempt only: its final update applies only while the row still carries the `claimed_at` it was claimed with, so it never overwrites the second worker's claim or outcome.

- **Security mail is claimed first**, then transactional, then marketing. A large announcement cannot delay a login code (10-minute lifetime) or reset link until it expires.
- **A cancel during a send stands.** The worker's final update applies only to a row still `sending`. A row that an unsubscribe, account deletion or credential event cancelled while its SMTP call was in flight is never requeued, marked sent, or given back a recipient address. The attempt is still logged.
- **A stopped worker hands its claims back.** On SIGTERM or SIGINT it finishes the current message and returns the rest of its batch to `queued` straight away, rather than leaving them for the 10-minute stuck window.
- **One failing step does not stop mail.** Recovery resolution, announcement fan-out, the stuck-row requeue, and each send are isolated. A failure is logged with its traceback, and the cycle still claims and sends.

## §8 Marketing mail and one-click unsubscribe

- **Consent is checked when the email is created and again when it matters.** The audience is active, undeleted, email-verified, newsletter-opted-in customers at the moment the worker reaches them; opting out (link or profile) cancels that customer's queued marketing mail, and account deletion cancels all of it.
- **Staff text is data.** Subject and intro are normalized, the subject collapsed to one line (no header injection), and both are autoescaped in the HTML; nothing is marked safe.
- **The unsubscribe token** is `django.core.signing` over the customer's id with a purpose salt — never the email, because the payload is readable. It is unforgeable, does not expire (a replayed unsubscribe is harmless), and verifies against `SECRET_KEY_FALLBACKS` so a key rotation does not break sent links.
- **GET changes nothing.** Mail scanners and link previewers fetch URLs; only a POST (the storefront's confirm button, or the mail provider's RFC 8058 one-click POST) unsubscribes. The answer is the same for a live, unsubscribed or deleted customer, so the endpoint reveals nothing about accounts; only a forged token is refused. Throttled per IP.
- **RFC 8058 headers** (`List-Unsubscribe`, `List-Unsubscribe-Post`) point at the API's own public origin (`PUBLIC_API_BASE_URL`, https in staging and production), which is where providers POST.

