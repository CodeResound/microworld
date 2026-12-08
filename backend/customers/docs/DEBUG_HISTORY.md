# Debug History — Customers

## 2026-09-26 — Public reviews refused a shopper's token; the wishlist showed products the storefront no longer sells

**Endpoint/module:** `GET /api/v1/customers/public/reviews/` (`ProductReviewsPublicView`); `GET /api/v1/customers/me/wishlist/` and `GET /api/v1/customers/me/recently-viewed/` (`selectors.get_wishlist`, `get_recently_viewed`)
**Problem:** The storefront reported two defects (ROADMAP.md §18, requests 0.1 and 0.4).
1. The public review list answered a signed-in shopper's customer token with 401 `AUTHENTICATION_FAILED`, although `INTEGRATION.md` §3 said public endpoints ignore any `Authorization` header.
2. The wishlist listed archived products, so the storefront warned "some products may no longer be available".
Recently viewed filtered on `status` only, so a product under a deactivated brand stayed listed, and after inventory's fix of the same date its link would 404.
**Root cause:**
1. The view set `AllowAny` and no `authentication_classes`, so the project's staff authenticator ran and rejected the token. The app's other public views all declare `authentication_classes = []`; this one was missed.
2. `get_wishlist` had no visibility filter by design ("stays on the list but its card degrades"), and nothing else defined "on the storefront" in one place.
**Changed files:** `customers/views.py`, `customers/selectors.py`, `customers/registry.py`, `customers/tests/test_selfservice.py`, `core/tests/test_public_routes_ignore_tokens.py`
**Fix summary:**
1. `ProductReviewsPublicView` declares `authentication_classes: list = []`.
2. Both reads filter with inventory's `publicly_visible_q("product__")` (published, active brand, active category). Hidden wishlist rows are kept and reappear when the product returns. The staff read passes `include_hidden=True` and still sees every row.
**Contract impact:** Narrower results on two customer reads, and public reviews honour the documented token rule. Endpoint versions bumped; `INTEGRATION.md` §2 records the new inventory selector call.
**Tests added/updated:** `customers/tests/test_selfservice.py::test_hidden_products_leave_the_wishlist_read_until_republished`; public reviews in `core/tests/test_public_routes_ignore_tokens.py`.
**Notes for future AI:** When another app owns the definition of "visible", import its selector rather than restating the condition. A second copy is how the wishlist and recently viewed drifted from the storefront.

---

## 2026-08-18 — The login lockout counter was defeatable by sending guesses in parallel

**Endpoint/module:** `POST /api/v1/customers/login/` (`customers.services.login_customer`)
**Problem:** `failed_login_count` advanced by one no matter how many wrong-password attempts arrived at once. Four concurrent guesses left the counter at 1, not 4, so `LOCKOUT_FAILURE_LIMIT` (5) was never reached and the account never locked. The control that exists to stop credential stuffing was bypassed by the single technique credential stuffing always uses.
**Root cause:** `customer.failed_login_count += 1` is a read-modify-write in Python. Every concurrent request loaded the same row, incremented its own in-memory copy from the same starting value, and wrote back the same number. Sequential testing — which is what `test_auth.LoginTests.test_lockout_after_five_failures` does, correctly — cannot observe this.
**Changed files:** `customers/services.py`, `customers/tests/test_transaction_safety.py` (new)
**Fix summary:** The increment moved into the database as `F("failed_login_count") + 1` via a queryset `.update()`, followed by a targeted `refresh_from_db` to evaluate the threshold. `.update()` bypasses `auto_now`, so `updated_at` is written explicitly. The deliberate decision *not* to wrap this path in `atomic()` is preserved and still documented on `login_customer` — the counter write has to COMMIT even though the call ends in a raise, or the lockout could never engage.
**Contract impact:** None. No request or response shape changes; the endpoint simply enforces the limit it already documented.
**Tests added/updated:** `customers/tests/test_transaction_safety.py::ConcurrentLockoutCounterTests` — PostgreSQL-only. Four threads synchronized on a `threading.Barrier` inside the password check, so every thread provably holds its own stale copy before any writes; asserts the counter reaches 4. A second test asserts the lockout still engages at the limit. Verified to fail against the pre-fix code.
**Notes for future AI:** A residual race remains and is benign: two threads can both observe the count crossing the threshold and both write the same `lockout_until`. That is idempotent, so it is left alone rather than serialized with a row lock the login path does not otherwise need. Separately — `mock.patch` inside worker threads races on the restore and leaks into the next test; patch from the main thread around the thread lifecycle.

---

## 2026-09-26 — A refresh racing a password change could mint a session that outlived it

**Endpoint/module:** `customers.services.refresh_customer_session`, `customers.authentication.CustomerJWTAuthentication`
**Problem:** Found while building email recovery (ROADMAP.md §17), the same race fixed on the staff surface in Phase 2. A password change revokes every session it can see and stamps `password_changed_at`; a refresh already holding its row lock could commit a new session just after, which the revoke pass never saw and whose `created_at` was later than `password_changed_at`, so the "session predates the password change" check passed.
**Root cause:** Session age was judged by `created_at`, which rotation resets.
**Changed files:** `models.py` (`CustomerSession.auth_time`), migration `0003_customer_email_security`, `services.py` (`issue_customer_session`, `refresh_customer_session`, `session_predates_password_change`), `authentication.py`
**Fix summary:** `auth_time` is set at login and copied through rotation; the authenticator and refresh compare it (or `created_at` on older rows) with `password_changed_at`.
**Contract impact:** None to shapes; a refresh after a password change answers `CUSTOMERS_REFRESH_INVALID`.
**Tests added/updated:** `test_email_security.SessionAgeTests`; `PasswordResetTests.test_old_access_token_and_refresh_die`.
**Notes for future AI:** Keep the customer and staff session designs in step; this bug existed in both because the customer surface mirrored the staff one.

---

## 2026-09-27 — Refreshing restarted the 7-day absolute session limit

**Endpoint/module:** `POST /api/v1/customers/refresh/` (`services.refresh_customer_session`, `services.issue_customer_session`)
**Problem:** Found by the 2026-09-27 security audit. The docs promise a 7-day absolute session limit, but each rotation built the replacement session through `issue_customer_session`, which stamped `expires_at = now + AUTH_SESSION_ABSOLUTE_LIFETIME`. A session refreshed at least once per 12-hour idle window therefore never expired — a stolen refresh token stayed usable indefinitely.
**Root cause:** Rotation reused the sign-in helper, which always computes fresh lifetimes. The staff side (`authenticate.services._rotate_locked_session`) had always copied `expires_at` forward; the customer mirror did not.
**Changed files:** `customers/services.py`, `customers/tests/test_auth.py`, `docs/API.md`, `docs/INTEGRATION.md`, `docs/DATA_CONTRACT.md`, `concepts/customers_flows.md`
**Fix summary:** `issue_customer_session` takes an optional `expires_at`; rotation passes the old session's, so the absolute limit runs from sign-in. The idle expiry is still renewed on every refresh (uncapped, as on staff — the refresh and the authenticator check both expiries, so an idle expiry past the absolute one has no effect). A sign-in still gets a fresh 7 days.
**Contract impact:** No shape change; the endpoint now enforces the limit it documented. A shopper is asked to sign in again 7 days after sign-in (`CUSTOMERS_REFRESH_INVALID`).
**Tests added/updated:** `test_auth.RefreshRotationTests.test_rotation_keeps_the_absolute_expiry` — refreshes every 11 hours under a patched clock, asserting each replacement keeps the sign-in's `expires_at`, then that a refresh past it is refused and the session revoked. Failed on the pre-fix code at the first rotation.
**Notes for future AI:** Keep the customer and staff session designs in step — this is the second defect (after `auth_time`, 2026-09-26) that existed because the customer surface copied the staff one incompletely.

---

## 2026-09-27 — A duplicate wishlist save or review racing the first returned a 500

**Endpoint/module:** `POST /api/v1/customers/me/wishlist/` (`services.add_to_wishlist`), `POST /api/v1/customers/me/reviews/` (`services.submit_review`)
**Problem:** Found by the 2026-09-27 security audit. Both checked for an existing row and then inserted. Two identical requests passing the check together (a double-tap on the heart, a retried submit) sent the second insert into the unique constraint; the `IntegrityError` escaped as a 500 instead of `CUSTOMERS_WISHLIST_DUPLICATE` / `CUSTOMERS_REVIEW_DUPLICATE`, and on PostgreSQL it aborted the request's transaction.
**Root cause:** Check-then-insert with no handling for the constraint that actually guarantees uniqueness. `create_stock_alert` already handled it.
**Changed files:** `customers/services.py`, `customers/tests/test_account_sessions_reviews.py`, `customers/tests/test_transaction_safety.py`, `docs/API.md`, `docs/INTEGRATION.md`
**Fix summary:** As in `create_stock_alert`: the insert runs in its own savepoint (`transaction.atomic()`), and an `IntegrityError` becomes the existing duplicate `RuleError`. The pre-check stays for the common case. The savepoint is what keeps the surrounding `@transaction.atomic` usable on PostgreSQL.
**Contract impact:** None beyond the 500 becoming the documented duplicate code (400).
**Tests added/updated:** `test_account_sessions_reviews.DuplicateInsertRaceTests` (every backend: the pre-check is made to miss an existing row so the insert collides; failed on the pre-fix code with `IntegrityError`); `test_transaction_safety.ConcurrentDuplicateInsertTests` (PostgreSQL only: two threads held at a barrier after the pre-check, asserting one success and one duplicate code).
**Notes for future AI:** A uniqueness pre-check is a courtesy, never the guarantee. Wherever a unique constraint backs a rule, catch `IntegrityError` on the insert inside a savepoint.

---

## 2026-09-27 — A non-object password-reset body crashed the per-email throttle (unauthenticated 500)

**Endpoint/module:** `POST /api/v1/customers/password/reset/` (`views._ResetEmailThrottle`)
**Problem:** Found by the 2026-09-27 security audit. A JSON array body made `get_cache_key` call `list.get` — an `AttributeError` and a 500 for an anonymous caller, before the serializer ran.
**Root cause:** DRF runs throttles before the view, so the throttle reads the raw body. The staff surface had the same defect (`authenticate/docs/DEBUG_HISTORY.md` 2026-09-27).
**Changed files:** `customers/views.py`, `customers/tests/test_auth.py`, `docs/API.md`
**Fix summary:** The key is taken only from a `Mapping` body with a text `email`; anything else gives no key, the throttle skips, and the serializer answers `VALIDATION_ERROR` (400). A non-text email can never be a valid address, so ignoring it opens no bypass.
**Contract impact:** None beyond the 500 becoming the documented `VALIDATION_ERROR`.
**Tests added/updated:** `test_auth.ResetThrottleKeyTests` (rate switched on; array body failed on the pre-fix code with a 500; non-text emails).
**Notes for future AI:** Test settings disable this rate, which makes DRF skip `get_cache_key` altogether; patch a rate in to test a throttle key. The customers views also read `request.data.get(...)` directly on authenticated routes (wishlist, reviews, stock alerts, staff restore) — an array body there is still a 500, reported for a later fix.

---

## 2026-09-27 — Login told an unknown email from a real one, by timing and by the lockout

**Endpoint/module:** `POST /api/v1/customers/login/` (`services.login_customer`, new `services._fail_unknown_login`, `services._dummy_password_hash`)
**Problem:** Found by the 2026-09-27 security audit; fix approved by the owner ("lock unknown emails too, keep the 429"). Two account-enumeration oracles despite the identical `CUSTOMERS_CREDENTIALS_INVALID`:
1. An unknown email ran `make_password` and then `check_password` — two Argon2 hashes — while a real account's wrong password ran one, so unknown addresses answered measurably slower.
2. Only a real account could reach `CUSTOMERS_ACCOUNT_LOCKED`. Five wrong passwords followed by a sixth attempt proved whether an address had an account.
**Root cause:**
1. The timing equalizer hashed a fresh throwaway password on every call instead of checking against a stored hash.
2. The lockout counter lives on the `Customer` row, so an address with no row had no counter and could never lock.
**Changed files:** `customers/services.py`, `customers/constants.py` (`UNKNOWN_LOGIN_FAILURE_TTL`), `customers/tests/test_auth.py`, `docs/API.md`, `docs/INTEGRATION.md`, `docs/SECURITY.md`, `concepts/customers_flows.md`
**Fix summary:** An unknown email is refused by `_fail_unknown_login` in the same order as a real account: a lock in force is refused first (`AccountLockedError` with `locked_until`); then one `check_password` against `_dummy_password_hash()` (made once per process, `functools.cache`); then the failure is counted in the Django cache under `salted_hmac` of the normalized address, never the address; the 5th consecutive failure locks it for 15 minutes. The count uses numbered `cache.add` slots (`_claim_slot`), which are atomic on every backend including the production database cache, where `incr` is a read-modify-write that would undercount parallel guesses exactly as the 2026-08-18 defect did. The real-account path and its `F()` increment are unchanged.
**Contract impact:** No shape or code change. An address with no account can now answer 429 `CUSTOMERS_ACCOUNT_LOCKED` after 5 failures, with the same body as a real account.
**Tests added/updated:** `test_auth.UnknownEmailLockoutTests` (6 tests): an unknown email locks after 5 failures with the same body shape and a 15-minute `locked_until`; known and unknown answers are identical through the lock; case and spacing variants share one count; no cache key contains the address; 3 unknown logins make 1 `make_password` (the dummy) and 3 `check_password`, and a known login 1 more check; a locked address of either kind is refused without a password check. All six failed on the pre-fix code.
**Notes for future AI:** Anything that can answer differently for an existing account is an enumeration oracle — the status, the body, the order of checks, and the work done. Residual, documented in `SECURITY.md` §2: an unknown address's failures expire after 24 hours each, a real account's are kept until a success or a lock.

---

## 2026-09-27 — Resending a login code was uncapped, a mail flood against any inbox

**Endpoint/module:** `POST /api/v1/customers/login/resend/` (`services.resend_challenge`, `services.open_challenge`)
**Problem:** Found by the 2026-09-27 security audit. `resend_challenge` had no per-challenge cap and did not count against the 5-codes-an-hour budget that new challenges respect. Anyone holding a live challenge id could mail the account's inbox 20 times a minute (the per-IP `customer_code` throttle was the only limit) — for example after registering with a victim's address and signing in from a new device.
**Root cause:** The hourly budget counted `EmailChallenge` rows, and a resend creates no row.
**Changed files:** `customers/services.py`, `customers/selectors.py` (`count_challenges_opened_since`), `customers/constants.py` (`MAX_RESENDS_PER_CHALLENGE`), `customers/tests/test_email_security.py`, `docs/API.md`, `docs/INTEGRATION.md`, `docs/SECURITY.md`, `concepts/customers_flows.md`
**Fix summary:** A challenge is resent at most 3 times (cache slots per challenge, held for `CODE_TTL`), and each resend takes one slot of a per-customer resend budget held for an hour. The hourly budget is now new challenges plus live resend slots, checked by both `open_challenge` and `resend_challenge`; the resend's budget slot is claimed within what new challenges left, so parallel resends cannot overshoot. A refused resend releases its per-challenge slot. The challenge is still validated first, so a dead one answers `CUSTOMERS_CHALLENGE_INVALID`. Both refusals reuse `CUSTOMERS_OTP_RATE_LIMITED` (429). The challenge count moved into a selector (it was an inline query in the service).
**Contract impact:** `login/resend/` can answer 429 `CUSTOMERS_OTP_RATE_LIMITED`; login, `me/security/otp/` and `me/delete/` reach that answer sooner once resends were used. No new code.
**Tests added/updated:** `test_email_security.ResendCapTests`: 3 resends then 429 with no 5th email queued; 1 challenge + 3 resends + 1 challenge spend the budget, so the next login is 429; a resend after 5 challenges is 429 and queues nothing; a wrong-device resend still answers `CUSTOMERS_CHALLENGE_INVALID`. The first three failed on the pre-fix code (202).
**Notes for future AI:** Any endpoint that sends mail on request needs a per-target cap, not only a per-IP throttle: the attacker chooses the target, and IPs are cheap.

---

## 2026-09-27 — Password re-checks after login were unthrottled; email change had no rate of its own

**Endpoint/module:** `POST /api/v1/customers/me/password/`, `POST /api/v1/customers/me/email/`, `POST /api/v1/customers/me/delete/` (`views.PasswordChangeView`, `EmailChangeView`, `DeleteAccountView`)
**Problem:** Found by the 2026-09-27 security audit. The three endpoints verify the current password but had only the project's default user rate (1000/hour), and a wrong password there never feeds the login lockout, so a stolen access token was a password-guessing oracle. Email change, which mails the new and the old address per request, had no rate of its own either.
**Root cause:** Scoped throttles were applied to the public endpoints only; the self-service password checks were overlooked.
**Changed files:** `customers/views.py` (`_PerCustomerThrottle`, `_PasswordCheckThrottle`, `_EmailChangeThrottle`), `customers/constants.py` (`THROTTLE_SCOPE_PASSWORD_CHECK`, `THROTTLE_SCOPE_EMAIL_CHANGE`), `customers/tests/test_email_security.py`, `docs/API.md`, `docs/INTEGRATION.md`, `docs/SECURITY.md`, `concepts/customers_flows.md`. The rates (`customer_password_check` 10/hour, `customer_email_change` 5/hour; `None` in testing) were added to `core/settings` in the same change.
**Fix summary:** A per-customer throttle base (`_PerCustomerThrottle`, keyed like `ScopedRateThrottle` on the customer) with one subclass per scope, since a view can carry only one `throttle_scope`. The three views share `customer_password_check`; email change also carries `customer_email_change`.
**Contract impact:** The three endpoints can answer `RATE_LIMIT_EXCEEDED` (429, `Retry-After`) sooner. No shape change.
**Tests added/updated:** `test_email_security.PasswordRecheckThrottleTests` (rates patched on, as testing settings turn them off): three wrong-password calls across the three endpoints spend a 3/hour budget and the next call to each is 429 `RATE_LIMIT_EXCEEDED` with `Retry-After`, while another customer is unaffected; email change stops at its own 2/hour while password change still answers. Both failed on the pre-fix code.
**Notes for future AI:** The staff surface got the twin scope (`auth_password_check`) in the same audit. Keep the two surfaces in step.

---

## 2026-09-27 — A moderator could approve review text edited after they read it

**Endpoint/module:** `POST /api/v1/customers/admin/reviews/<pk>/moderate/` (`services.moderate_review`)
**Problem:** Found by the 2026-09-27 remaining audit. `edit_review` puts a review back to `pending` with new text; `moderate_review` checked only `status == pending`, on an unlocked row, with no version. A moderator who loaded the queue, then approved, published whatever the customer had swapped in meanwhile.
**Root cause:** Moderation identified the review by id alone, not by the content the moderator saw.
**Changed files:** `customers/services.py`, `customers/selectors.py` (`lock_review_for_update`), `customers/serializers.py` (`ModerateSerializer.expected_updated_at`, `ReviewModerationSerializer.updated_at`), `customers/constants.py` (`REVIEW_CHANGED`), `customers/views.py`, tests, `docs/API.md`, `docs/INTEGRATION.md`, `docs/SECURITY.md` §10, `concepts/customers_flows.md`
**Fix summary:** The queue row carries `updated_at`; the moderate request must echo it as `expected_updated_at`. The service locks the review row, checks the status, then compares `updated_at` and refuses a mismatch with the new `CUSTOMERS_REVIEW_CHANGED` (409). Internal callers that pass no version use their own copy's `updated_at`.
**Contract impact:** Breaking for the staff client: `expected_updated_at` is required (400 without it). New 409 code. Queue rows gain `updated_at` (additive).
**Tests added/updated:** `test_audit_fixes.ModerationVersionTests` (3 tests; all failed before). `test_selfservice.ReviewTests` moderation calls now send the version.
**Notes for future AI:** Any approve-what-you-saw action needs the version the actor saw. `updated_at` is the version here because every edit and every verdict bumps it.

---

## 2026-09-27 — "This wasn't me" links outlived a settled email change (owner decision D-a)

**Endpoint/module:** `POST /api/v1/customers/email/revert/` (`services._token_matches_account`, `email_handlers.render_email_change_notice`)
**Problem:** The revert link survived every credential event for its 7 days, so whoever held the old inbox could undo a legitimate, finished change and lock the owner out for a week.
**Root cause:** Deliberate at the time (so an attacker's reset could not cancel the owner's way back); the owner decided on 2026-09-27 that it must lapse once the change is settled.
**Changed files:** `customers/services.py` (`email_change_settled`), `customers/email_handlers.py`, `customers/constants.py` (comment), tests, `docs/SECURITY.md` §7/§9, `docs/API.md` §10.4, `docs/INTEGRATION.md`, `docs/DATA_CONTRACT.md` §7, `concepts/customers_flows.md`
**Fix summary:** A revert token is refused (`CUSTOMERS_TOKEN_INVALID`) once the account's email is no longer the token's `target_email` (the new address was verified) and `password_changed_at` is later than the token's `created_at`. The notice renderer mints no link when the change is already settled at send time, compared with the queued email's `created_at`.
**Contract impact:** A revert link can now answer `CUSTOMERS_TOKEN_INVALID` within its 7 days. No shape change.
**Tests added/updated:** `test_audit_fixes.RevertLinkLifetimeTests` (4 tests): refused after verification then a password change (failed before); still works after a password change while pending, and after verification alone; no link minted for a settled change (failed before).
**Notes for future AI:** Both conditions are required. The accepted trade-off (an attacker with the password who completes both also ends the owner's recourse) is written in `SECURITY.md` §7; do not "fix" it without the owner.

---

## 2026-09-27 — Non-object request bodies were 500s on four writes

**Endpoint/module:** `POST …/me/wishlist/`, `POST …/me/reviews/`, `POST …/me/stock-alerts/`, `POST …/admin/<pk>/restore/`
**Problem:** Found by the remaining audit. The views called `request.data.get(...)` before any serializer, so a JSON array body raised `AttributeError` — a 500. Restore's `reason` had no length limit and no Unicode normalization (§39.2).
**Root cause:** Hand-rolled field parsing in views instead of serializers.
**Changed files:** `customers/views.py`, `customers/serializers.py` (`WishlistAddSerializer`, `ReviewSubmitSerializer`, `StockAlertCreateSerializer`, `RestoreSerializer`), tests, docs
**Fix summary:** Each body goes through a serializer first, so a non-object body is `VALIDATION_ERROR` (400). `RestoreSerializer.reason` has the block reason's rules (≤ 255, normalized), optional. A review is now validated in full before the product is looked up.
**Contract impact:** 500 → 400 on bad bodies; restore rejects a reason over 255. No shape change.
**Tests added/updated:** `test_audit_fixes.NonObjectBodyTests` (3 tests, 5 cases; all failed before).
**Notes for future AI:** A view never reads `request.data` fields directly; a serializer does.

---

## 2026-09-27 — A profile edit could undo a concurrent block or reset

**Endpoint/module:** `PATCH /api/v1/customers/me/` (`services.update_profile`)
**Problem:** `update_profile` did a full `customer.save()` on `request.user`, loaded at authentication. A block, reset or email change committed while the request was in flight was overwritten with the stale copy — e.g. a blocked account came back active.
**Root cause:** Full-row save of a long-lived instance.
**Changed files:** `customers/services.py`, tests, `docs/API.md` §2.2, `docs/INTEGRATION.md`
**Fix summary:** `save(update_fields=[*changed fields, "updated_at"])`.
**Contract impact:** None.
**Tests added/updated:** `test_audit_fixes.ProfileWriteBackTests` (failed before).
**Notes for future AI:** Never full-save `request.user`.

---

## 2026-09-27 — Account deletion could race a checkout

**Endpoint/module:** `POST /api/v1/customers/me/delete/confirm/` (`services.confirm_account_deletion`)
**Problem:** The open-obligation guards ran before the customer row was locked, outside the anonymizing transaction; an order placed between the check and the anonymization left an open order on an anonymized account.
**Root cause:** Check-then-act across two transactions.
**Changed files:** `customers/services.py`, `customers/selectors.py` (`lock_customer_for_update`), tests, `docs/SECURITY.md` §8, `docs/INTEGRATION.md` §2, `docs/DATA_CONTRACT.md` §1
**Fix summary:** New selector `lock_customer_for_update(customer_id)`. Deletion takes it and runs the guards under it, inside the transaction that anonymizes. The code check stays outside (its failure count must commit). Orders' checkout is to take the same lock (documented in `INTEGRATION.md` §2; the orders change is its own).
**Contract impact:** None.
**Tests added/updated:** `test_audit_fixes.DeletionLockTests` (the guards run after the lock; failed before); PostgreSQL-only `test_transaction_safety.DeletionVersusCheckoutTests` (an obligation committed by a lock holder blocks the deletion).
**Notes for future AI:** The protection is only complete once checkout takes the lock too.

---

## 2026-09-27 — Login CSRF: form posts could sign a browser in to another account

**Endpoint/module:** `POST /api/v1/customers/login/`, `POST /api/v1/customers/login/verify/`
**Problem:** Both set the refresh and device cookies and accepted form-encoded bodies, but the `Origin` check guarded only refresh and logout. A cross-site form could sign a victim's browser in to the attacker's account.
**Root cause:** The Origin check was applied to the cookie readers, not the cookie setters.
**Changed files:** `customers/views.py`, tests (`test_auth` login helpers send JSON; `CookieTransportTests` sends an Origin), docs
**Fix summary:** Both views run `_origin_refused` first (staging/production only, as refresh does) and accept only `JSONParser`.
**Contract impact:** Breaking for a non-JSON client: 415 `UNSUPPORTED_MEDIA_TYPE`; in staging/production a missing or unlisted Origin is 403 `CUSTOMERS_ORIGIN_NOT_ALLOWED`.
**Tests added/updated:** `test_audit_fixes.LoginOriginTests` (3), `LoginJsonOnlyTests` (2 cases); the refusals failed before.
**Notes for future AI:** Any new endpoint that sets a customer cookie must run `_origin_refused` and be JSON-only.

---

## 2026-09-27 — The admin "blocked" filter listed deleted accounts; the query lived in the view

**Endpoint/module:** `GET /api/v1/customers/admin/?status=blocked` (`views.CustomerAdminListView`, `selectors.search_customers`)
**Problem:** The view filtered `is_active=False`, which also matches every deleted (anonymized) account.
**Root cause:** "Blocked" was read as "inactive"; the filter was a query in the view.
**Changed files:** `customers/selectors.py`, `customers/views.py`, tests, docs
**Fix summary:** `search_customers(q, status=)` owns the filter; `blocked` is `is_active=False, deleted_at IS NULL`.
**Contract impact:** Deleted accounts leave the `blocked` list.
**Tests added/updated:** `test_audit_fixes.BlockedFilterTests` (failed before).
**Notes for future AI:** A deleted account is inactive but not blocked.

---

## 2026-09-27 — The squatted-account purge reached into the orders model

**Endpoint/module:** `purge_expired_tokens` (`services.purge_expired_security_records`)
**Problem:** The purge filtered on `orders__isnull`, naming the orders relation from customers (a `FieldError` without the orders app) and ignoring the deletion guards orders registers.
**Root cause:** A shortcut past the guard inversion the app already uses.
**Changed files:** `customers/services.py`, `customers/selectors.py` (`get_squatted_accounts`), tests, docs
**Fix summary:** Candidates come from a selector that names no other app; each is skipped when `open_obligations` names something, and deleted in a savepoint that keeps the row on `ProtectedError`/`RestrictedError` (an order, settled or not, references it with PROTECT).
**Contract impact:** None.
**Tests added/updated:** `test_audit_fixes.PurgeGuardTests` (3 tests; the guard and protected cases failed before).
**Notes for future AI:** `core/management/commands/purge_expired_tokens.py`'s help text still says "no orders"; accurate in effect, owned by core.

---

## 2026-09-27 — Refresh treated every inactive token as theft; expiry was recorded as rotation

**Endpoint/module:** `POST /api/v1/customers/refresh/` (`services.refresh_customer_session`)
**Problem:** Any inactive refresh hash (signed out, evicted, expired) answered `CUSTOMERS_REFRESH_REUSED` and revoked the family, whereas staff does so only for a `rotated` token; expired sessions were revoked with reason `rotated`, so a second presentation of an expired token looked like reuse and the audit trail was wrong.
**Root cause:** The reuse branch did not look at why the session ended.
**Changed files:** `customers/services.py`, `customers/constants.py` (`SessionRevocationReason.EXPIRED`), migration `0007_session_expired_reason_purge_indexes`, tests, docs
**Fix summary:** Reuse = a stale row revoked as `rotated`; anything else is `CUSTOMERS_REFRESH_INVALID`. Expired sessions are revoked as `expired`.
**Contract impact:** Some 401 codes change from `REFRESH_REUSED` to `REFRESH_INVALID` (both mean "sign in again"). New choice value.
**Tests added/updated:** `test_audit_fixes.RefreshClassificationTests` (4 tests; the three non-rotated cases failed before).
**Notes for future AI:** Keep this in step with `authenticate._handle_missing_active_session`.

---

## 2026-09-27 — Concurrent address writes and same-device sign-ins were 500s

**Endpoint/module:** `POST/PATCH …/me/addresses/` (`services.create_address`, `update_address`); login, login/verify, refresh (`services.issue_customer_session`)
**Problem:** Both were check-then-insert against unique or partial-unique constraints: two first addresses at once both claimed the defaults (the second insert broke the one-default constraint), or both passed the 10-address limit; two sign-ins on one device both missed the other's new session and the second insert broke the one-active-session-per-device constraint.
**Root cause:** No serialization between the check and the write.
**Changed files:** `customers/services.py`, `customers/selectors.py`, `customers/constants.py` (`SESSION_CONFLICT`), `customers/views.py`, tests, docs
**Fix summary:** Address writes take `lock_customer_for_update` first. The session insert runs in a savepoint; on `IntegrityError` the session committed meanwhile on that device is replaced and the insert retried once; a second collision is the new `CUSTOMERS_SESSION_CONFLICT` (409). (A customer lock in the session path would deadlock against refresh, which holds the session row first.)
**Contract impact:** New 409 code, rare.
**Tests added/updated:** `test_audit_fixes.SessionInsertCollisionTests` (simulated collision; failed before), `AddressLockTests`; PostgreSQL-only `test_transaction_safety.ConcurrentAddressTests` (2), `ConcurrentSameDeviceSessionTests`.
**Notes for future AI:** Lock order is customer row first, then session/order/stock rows.

---

## 2026-09-27 — Wishlist, reviews and activity tracking used `status` alone for "on the storefront"

**Endpoint/module:** `POST …/me/wishlist/`, `POST …/me/reviews/`, `POST …/me/activity/`
**Problem:** They accepted a published product under a withdrawn brand, category or department, which the storefront hides.
**Root cause:** A second, narrower copy of inventory's visibility rule (the defect recorded on 2026-09-26 for the reads).
**Changed files:** `customers/services.py`, `customers/selectors.py` (`get_storefront_product`), `customers/views.py`, tests, docs
**Fix summary:** The services use `inventory.selectors.is_product_publicly_visible`; the activity view's rule moved into `selectors.get_storefront_product` (404 for a hidden product). Stock alerts' inline query now uses the same selector.
**Contract impact:** Those products are refused (`…_PRODUCT_UNAVAILABLE` / 404). No shape change.
**Tests added/updated:** `test_audit_fixes.StorefrontVisibilityTests` (3; all failed before). `DuplicateInsertRaceTests` now stubs the duplicate pre-check selectors instead of every `exists()`.
**Notes for future AI:** Import inventory's selector; never restate the condition.

---

## 2026-09-27 — Session rows were never purged; purge and prune scans had no index

**Endpoint/module:** `purge_expired_tokens`, `prune_activity_events`, refresh reuse detection
**Problem:** Every refresh inserts a `CustomerSession` row and none was ever deleted; the reuse path's `family_id` filter, the token purge's `expires_at` filter and the activity prune's `created_at` filter had no usable index.
**Root cause:** Retention and index planning missed these paths.
**Changed files:** `customers/services.py`, `customers/constants.py` (`SESSION_RETENTION_AFTER_EXPIRY` = 90 days), `customers/models.py`, migration `0007_session_expired_reason_purge_indexes`, tests, `docs/DATA_CONTRACT.md`
**Fix summary:** The purge deletes sessions whose absolute `expires_at` is more than 90 days past (returned as `sessions`). Indexes `idx_csession_family`, `idx_csession_expires`, `idx_ctoken_expires`, `idx_activity_time`, each with its query in the migration comment and `DATA_CONTRACT.md`.
**Contract impact:** None for clients; the purge command's summary gains `sessions=`.
**Tests added/updated:** `test_audit_fixes.SessionPurgeTests` (2; failed before).
**Notes for future AI:** The 90-day window is a chosen retention for the login trail; change the constant, not the query.
