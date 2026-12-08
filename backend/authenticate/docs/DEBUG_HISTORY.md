# Debug History — Authenticate

## 2026-08-01 — Django admin bypassed the authority hierarchy and both audit trails

**Endpoint/module:** `authenticate.admin` (`UserAdmin`, `UserSecurityStateAdmin`)
**Problem:** An authorization probe used a Superadmin's Django admin session to promote a Staff to Superadmin — setting `authority_type`, `is_staff`, and `is_superuser` in one POST — and separately to reactivate a blocked account. Both succeeded (302). Both wrote **zero** `AuthEvent` and **zero** `AuditEvent` rows. The unblock also left `User.is_active = True` while `UserSecurityState.blocked_at` stayed set, so the two rows disagreed about whether the account was blocked: anything reporting on `blocked_at` would say yes while login said no.
**Root cause:** `UserAdmin.readonly_fields` protected `password` and `id` but left `authority_type`, `is_active`, `username`, and the `PermissionsMixin` flags editable. A `ModelAdmin` form runs the model's own field validation and nothing else — not `_MANAGED_TIER` (which confines a Superadmin to managing the Admin tier), not `block_account`/`restore_account` (which write both rows and audit the change), not `normalize_unicode` (§39.2). The module docstring asserted "Admin never bypasses application validation", which was true of *field* validation and false of every business rule.
**Changed files:** `admin.py`
**Fix summary:** Every field carrying a service-layer invariant is now read-only: `username` (immutable by contract), `authority_type`/`is_staff`/`is_superuser` (set only under the authority hierarchy), `is_active` (half of a two-row block), and `groups`/`user_permissions` (the route by which a non-superuser staff account would gain model access at all). `UserSecurityState` is read-only throughout and no longer addable, since it is created by `create_account` alongside its `User`. `User` is no longer addable either — with `password` and `authority_type` read-only, the add form could only produce an account with no authority and an unusable password.
**Contract impact:** None at the API surface. Operationally, blocking, restoring, password resets, and authority changes must now go through their endpoints — which is where they were always specified to happen.
**Scope note:** This narrows what the admin can *do*. It does not change who may *reach* it, which is the larger question: `is_staff` is true for both Admin and Superadmin, and `is_superuser` is true for Superadmin, so a Superadmin still has read access to all 44 registered models — including applicants, leads, and uploaded files — that `access.py` denies it on every API route. Narrowing that is an authorization change (§28 item 5) and remains open.
**Tests added/updated:** `test_admin_hardening.py` — 8 tests covering authority escalation, flag grants, the blocked-account divergence, username immutability, add-permission on both models, and `AuthEvent` delete (which was already correctly refused).
**Notes for future AI:** In this project the Django admin is not a view onto the service layer, it is a parallel write path with none of its rules. Any field left editable there is a business rule that can be bypassed silently by whoever holds `is_superuser`. When registering a model, the default should be read-only, with editability argued for field by field.

---

## 2026-08-01 — Concurrent refresh violated the one-active-session-per-device constraint

**Endpoint/module:** `authenticate.services.refresh_session`, `authenticate.selectors`
**Problem:** Two refresh requests carrying the same token, arriving concurrently, both succeeded past the "is this session active" check and both inserted a replacement session. The second insert violated `uniq_active_session_per_device` and surfaced to the client as an unhandled `IntegrityError` — a 500 — while the original token had already been rotated away, so the user was also logged out. Reproduced deterministically in a probe that reads the row twice before either write.
**Root cause:** `refresh_session` read the active session with the unlocked `get_active_session_by_refresh_hash`, then entered `transaction.atomic()` to rotate it. The transaction made the two writes atomic but did nothing to stop a second reader from observing the same pre-rotation state — a classic read-then-write race. `issue_session` in the same module already used `select_for_update()`; the rotation path simply never did. Invisible to the suite because it runs on SQLite, where `select_for_update` compiles to nothing, so neither the bug nor the fix is observable there.
**Changed files:** `selectors.py` (`get_active_session_by_refresh_hash_for_update`), `services.py` (`refresh_session` restructured into `_handle_missing_active_session` + `_rotate_locked_session`)
**Fix summary:** The rotation now reads under `select_for_update(of=("self",))` inside the transaction, so the second request blocks until the first commits and then correctly finds no active session — which the existing reuse-detection path already handles. `of=("self",)` is required, not decorative: `select_related` pulls `user__security_state` through a LEFT OUTER JOIN, and PostgreSQL refuses `FOR UPDATE` against the nullable side of an outer join, so an unqualified lock would have failed on the production engine while passing on SQLite. The audit write and token build were moved outside the locked block so a row lock is not held across an `AuthEvent` insert.
**Contract impact:** None. No request or response shape changed; a race that returned 500 now returns the documented `REFRESH_REUSED` / `REFRESH_INVALID` 401.
**Tests added/updated:** `test_session_hardening.RefreshRotationLockTests` — asserts `FOR UPDATE` reaches the compiled SQL (skipped on backends without it, rather than passing vacuously), that the locking selector still resolves the active session, and that a second rotation of one token is refused as reuse. The actual two-thread race is now run on PostgreSQL by `test_transaction_safety.ConcurrentRefreshRotationTests` (2026-08-18 entry below).
**Notes for future AI:** A read-then-write across `transaction.atomic()` is not made safe by the transaction. If the decision to write depends on a row's current state, lock that row. And when a lock is added to a `select_related` queryset, check whether any of the joins are nullable — `of=("self",)` is usually the answer, and the failure without it appears only on PostgreSQL.

---

## 2026-08-01 — MFA was silently skipped for any TOTP device not named `default`

**Endpoint/module:** `authenticate.selectors` (TOTP lookups), `authenticate.services.login`
**Problem:** A confirmed `TOTPDevice` under any name other than `"default"` was invisible to login: `has_confirmed_mfa` returned `False`, no code was demanded, and the account authenticated on password alone. The user could see the device in the Django admin and reasonably believe MFA was protecting the account.
**Root cause:** Detection was name-scoped (`filter(user=user, name=TOTP_DEVICE_NAME, confirmed=True)`) while removal was not (`reset_mfa`/`disable_mfa` delete `filter(user=user)` across all names). The two halves disagreed, and they disagreed in the fail-open direction. `django_otp.plugins.otp_totp` is in `INSTALLED_APPS` and registers `TOTPDevice` in the admin, so a differently-named device is reachable in practice, not hypothetical.
**Changed files:** `selectors.py` (`get_confirmed_totp_devices` added; `get_confirmed_totp_device` and `has_confirmed_mfa` no longer name-scoped), `services.py` (`verify_totp_code` added; `login` and `disable_mfa` use it)
**Fix summary:** Any confirmed device now counts as enrollment, and `verify_totp_code` accepts a code from any of them — so a user holding two confirmed devices can authenticate with either. `get_unconfirmed_totp_device` stays name-scoped deliberately: it addresses the enrollment *this app* started, and widening it would let `mfa/verify/` confirm a secret the user never scanned here.
**Contract impact:** None at the API surface. Behavioural: an account with a differently-named confirmed device now requires a code at login where it previously did not.
**Tests added/updated:** `test_session_hardening.MfaDeviceNamingTests` — a differently-named device counts as enrolled, forces `MfaRequiredError` at login, and its code verifies; an unconfirmed device still does not count.
**Notes for future AI:** When one query decides "does this protection exist" and another decides "remove this protection", they must share a predicate. Extract it (here, `get_confirmed_totp_devices`) rather than repeating the filter — a divergence between the two is invisible until it is exploited.

---

## 2026-08-01 — `last_used_at` held the session's creation time

**Endpoint/module:** `authenticate.models.AuthSession`, `authenticate.authentication`
**Problem:** `AuthSession.last_used_at` was serialized to clients and used to order the "your active sessions" list, but nothing in the project ever wrote it — so it showed when the session was *created*. On the one screen where a user decides whether a device is still theirs, a long-idle session looked as recently used as an active one.
**Root cause:** The field was declared `auto_now_add=True`, which sets it once on insert. That reads like a sensible default and is why it survived review; a grep for writers returns only the declaration, the serializer, and the ordering.
**Changed files:** `core/settings/base.py` (`AUTH_SESSION_LAST_USED_RESOLUTION`), `authentication.py` (`_touch_last_used`)
**Fix summary:** `SessionBoundJWTAuthentication.get_user` refreshes the column once its value is older than `AUTH_SESSION_LAST_USED_RESOLUTION` (default 5 minutes). Writing on every request would add an UPDATE to the hot path of every authenticated call in the project; a coarse resolution buys an honest column for roughly one write per session per interval. Uses `QuerySet.update` so it is one statement and does not trip `auto_now` on `updated_at` — session *use* is not session *modification*.
**Contract impact:** None — the field already existed and was already serialized. Its values are now correct.
**Tests added/updated:** `test_session_hardening.LastUsedAtTests` — an authenticated request advances a stale value end-to-end through the API, and a fresh value is not rewritten (the bounded-cost half).
**Notes for future AI:** `auto_now_add` on a field whose name says "last" is worth a second look. If a column is displayed to a user, something must write it on the event it claims to describe.

---

## 2026-08-01 — "Best-effort" central-audit emit could roll back its caller's transaction

**Endpoint/module:** `authenticate.services._emit_to_central_audit`
**Problem:** The federated emit to `audit.services.record_event` documents that it never breaks the triggering action, and swallows every exception to that end. But it runs inline inside five `@transaction.atomic` callers (`create_managed_account`, `update_managed_account`, `block_account`, `restore_account`, `admin_reset_password`), and `record_event` performs an INSERT. On PostgreSQL a failed statement aborts the enclosing transaction: catching the exception does not clear that state, every later statement errors, and the eventual COMMIT silently degrades to a ROLLBACK. The endpoint would answer 201 for an account that was never created.
**Root cause:** A `try/except` around a database call inside an outer atomic block controls the Python exception but not the database's transaction state. Only a savepoint does. Not caught by the suite because it runs on SQLite, whose abort semantics differ — a probe against SQLite absorbs the failure cleanly, which is exactly why this was reported as a reasoned risk rather than a reproduced one.
**Changed files:** `services.py` (`_emit_to_central_audit`)
**Fix summary:** The `record_event` call is wrapped in its own `transaction.atomic()`, so a failure rolls back only that savepoint and leaves the caller's transaction usable. The promise the docstring makes now holds on the production engine, not only on the test one.
**Contract impact:** None.
**Tests added/updated:** `test_transaction_safety.CentralAuditEmitSavepointTests` — six PostgreSQL-only cases: one control asserting the abort semantics are live in the test environment (so the rest cannot pass vacuously), and one per `@transaction.atomic` caller asserting the write commits when `record_event` fails at the database. Added later than the fix, once `core.settings.testing_postgres` existed to run them; see the 2026-08-18 entry below. Verified non-vacuous by reverting the savepoint and confirming all five caller cases fail.
**Notes for future AI:** `except Exception` around a query inside `@transaction.atomic` is a false promise on PostgreSQL unless a savepoint is opened. The same shape is safe in `checklists/signals.py` and `notifications/signals.py` only because those defer to `transaction.on_commit`, which runs after the transaction has ended.

---

## 2026-08-01 — Administrative MFA reset recorded no origin

**Endpoint/module:** `authenticate.services.admin_reset_mfa`, `reset_mfa`
**Problem:** `admin_reset_mfa` accepted `ip_address` and `user_agent` from the view and passed neither on, so every administrative MFA removal landed in the audit trail with a null IP — on one of the few actions that strips a security control from another user's account.
**Root cause:** `reset_mfa` had no parameters for them, and the caller's arguments were silently dropped rather than failing.
**Changed files:** `services.py` (`reset_mfa`, `admin_reset_mfa`)
**Fix summary:** `reset_mfa` accepts `ip_address`/`user_agent` and forwards them to `record_auth_event`; `admin_reset_mfa` passes through what the view gave it.
**Contract impact:** None. `AuthEvent.ip_address` is populated where it previously was null.
**Tests added/updated:** None specific; covered incidentally by existing `admin_reset_mfa` tests.
**Notes for future AI:** A function that accepts a parameter it never reads is worth treating as a bug, not dead weight — the caller is passing it because it believes it matters somewhere.

---

## 2026-08-18 — Two PostgreSQL-only fixes had no test that could fail

**Endpoint/module:** `authenticate.services._emit_to_central_audit`, `authenticate.services.refresh_session` (test coverage)
**Problem:** Not a product defect — a verification one, and the entries above are where it was recorded rather than fixed. The 2026-08-01 savepoint fix shipped with "Tests added/updated: None that can prove it", and the rotation-lock fix shipped with a test that only inspects the compiled SQL. Both failure modes exist solely on PostgreSQL, the suite runs on in-memory SQLite, and the project had no PostgreSQL-backed settings module — so either fix could have been reverted at any point and every gate would still have gone green. A fix nothing can fail on is indistinguishable from a fix that was never applied.
**Root cause:** `pytest.ini` binds the suite to `core.settings.testing` (SQLite) and nothing else ever ran it. `scripts/ci.sh`'s own header said as much — "Add a Postgres-backed test settings module if you introduce Postgres-only features later" — but the Postgres-only features (the savepoint, the row lock, and the `pg_trgm` indexes before them) had already arrived without the module following.
**Changed files:** `core/settings/testing_postgres.py` (new), `authenticate/tests/test_transaction_safety.py` (new), `scripts/ci.sh`, `.github/workflows/ci.yml`, `.githooks/pre-push`, `requirements/README.md`
**Fix summary:** `core.settings.testing_postgres` runs the same suite against a real PostgreSQL (`test_`-prefixed database, so no developer database is touched), wired in as the `test-postgres` stage, a CI job of the same name, and a pre-push step that runs whenever a database is reachable. `test_transaction_safety.py` holds the two regression classes; both guard on `connection.vendor` and skip under the default SQLite run rather than passing vacuously. The concurrent-refresh case is made deterministic by pausing the first rotation inside the lock and then polling `pg_stat_activity` until the second backend is genuinely parked on it — a sleep would only have meant "probably queued by now", and asserting the block is itself the evidence the lock is real.
**Contract impact:** None. No source behaviour changed; the full 554-test suite passes unmodified on PostgreSQL.
**Tests added/updated:** `test_transaction_safety.CentralAuditEmitSavepointTests` (6) and `ConcurrentRefreshRotationTests` (1), plus a control case asserting the PostgreSQL abort semantics the first class depends on. Non-vacuity was verified, not assumed: with the savepoint and the `select_for_update(of=("self",))` both reverted, 7 of the 8 fail — the exception being the control, which asserts the database's behaviour rather than the app's.
**Notes for future AI:** When a fix's own entry says no test can prove it, that sentence is a work item, not a disclaimer — and it will not resurface on its own, because everything downstream of it stays green. The general rule: a regression test for engine-specific behaviour must skip on the wrong engine, never pass on it, or the skip silently becomes a pass the first time someone reads the summary line instead of the count.

---

## 2026-09-26 — A refresh racing a password change could mint a session that outlived it

**Endpoint/module:** `authenticate.services.refresh_session` / `_rotate_locked_session`, `authenticate.authentication.SessionBoundJWTAuthentication`
**Problem:** Found by the adversarial review of the email-recovery plan (ROADMAP.md §17), not reported in production. A password change, administrative reset, or (new) email reset revokes every session it can see and stamps `password_changed_at`. A refresh that already held its row lock could commit its rotated session just after that revoke pass: the new row was not in the set the reset revoked, and its `created_at` was later than `password_changed_at`, so the authenticator's "session began before the password change" test passed. An attacker holding a stolen refresh token could keep the account open through the very reset meant to lock them out.
**Root cause:** Session age was judged by `AuthSession.created_at`, which rotation resets to the rotation time. The question the test asks is when the credentials were last proven, and a rotated row does not know that.
**Changed files:** `models.py` (`AuthSession.auth_time`), migration `0007_staff_email_recovery_backup_codes`, `services.py` (`issue_session` sets it; rotation copies it; `session_predates_password_change`; refresh refuses a pre-change session), `authentication.py`
**Fix summary:** `auth_time` is set at login and carried unchanged through every rotation. Both the per-request authenticator and refresh compare `auth_time` (falling back to `created_at` for rows from before the migration) with `password_changed_at`. A session rotated in the race is therefore dead on arrival, whatever the timing.
**Contract impact:** None to request or response shapes. A refresh after a password change now answers `AUTH_REFRESH_INVALID` rather than rotating.
**Tests added/updated:** `test_recovery.SessionAgeTests` — rotation carries `auth_time`; a refresh after a password change is refused; a session created after the change from an older login is rejected with 401.
**Notes for future AI:** When a check asks "did this happen before X", make sure the timestamp you compare records the event you mean. `created_at` on a row that is re-created by rotation records the rotation, not the login.

---

## 2026-09-27 — Expired sessions held device slots and showed as signed in; a refused refresh's revocation was rolled back

**Endpoint/module:** `POST /api/v1/auth/login/` (`services.issue_session`), `POST /api/v1/auth/refresh/` (`services.refresh_session`, `_rotate_locked_session`), `GET /api/v1/auth/sessions/`, `GET /api/v1/auth/users/<id>/sessions/`
**Problem:** Found by the 2026-09-27 security audit.
1. A session past its idle (12h) or absolute (7d) expiry keeps `is_active=True` until something revokes it. `issue_session` counted every `is_active` row toward `AUTH_MAX_ACTIVE_DEVICES`, so devices that simply went quiet filled the cap and every new device was refused with `AUTH_DEVICE_LIMIT_REACHED` — permanently, for an account whose sessions all lapsed. Both session lists showed those dead sessions as signed in.
2. The refresh path revoked an expired, blocked-user or pre-password-change session and then raised `InvalidRefreshTokenError` from inside `refresh_session`'s `atomic()` block. The raise rolled the revocation back, so the row stayed `is_active` — the reason (1) never healed itself.
**Root cause:** "Active" (`is_active`) was treated as "live" in the device count and the lists; and the rotation raised inside the transaction whose writes it needed to keep. The customers surface already recorded the failure inside `atomic()` and raised after it (`customers.services.refresh_customer_session`); this side had not been brought into step.
**Changed files:** `authenticate/selectors.py` (`get_live_sessions_for_user`), `authenticate/services.py` (`issue_session`, `refresh_session`, `_rotate_locked_session`), `authenticate/views.py`, `authenticate/tests/test_services.py`, `authenticate/tests/test_accounts.py`, `docs/API.md`, `docs/INTEGRATION.md`, `docs/SECURITY.md`, `docs/DATA_CONTRACT.md`, `concepts/authenticate_flows.md`
**Fix summary:**
1. New selector `get_live_sessions_for_user` (unrevoked and within both expiries). `issue_session` still locks every `is_active` row (a same-device re-login must revoke even an expired one, because of `uniq_active_session_per_device`) but counts only live sessions against the cap. Both list views use the new selector. Revocation paths (`revoke_own_sessions`, `revoke_all_user_sessions`) still act on every `is_active` row, so "sign out everywhere" also cleans up expired rows.
2. `_rotate_locked_session` returns `None` after revoking a refused session; `refresh_session` raises `InvalidRefreshTokenError` after its `atomic()` block has committed. Reuse detection and the concurrent-refresh behaviour (`test_transaction_safety.test_second_concurrent_refresh_waits_and_is_refused_as_reuse`) are unchanged.
**Contract impact:** No shape or error-code change. Consumer-visible: login no longer refuses a device because of expired sessions, and the session lists no longer include them.
**Tests added/updated:** `test_services.TestExpiredSessionsAreNotLive` (device cap with expired sessions; live sessions still capped; expired and password-change refusals leave the session revoked); `test_accounts.TestOwnSessions.test_list_leaves_out_expired_sessions`, `test_superadmin_session_list_leaves_out_expired_sessions`. All failed on the pre-fix code.
**Notes for future AI:** `is_active` means "not revoked", never "usable" — use `get_live_sessions_for_user` wherever the question is "is this device signed in". And never raise from inside an `atomic()` block whose writes must survive the error; record the failure and raise after the block.

---

## 2026-09-27 — A malformed login or reset body crashed the per-name throttle (unauthenticated 500)

**Endpoint/module:** `POST /api/v1/auth/login/` (`throttling.LoginUsernameThrottle`), `POST /api/v1/auth/password/reset/` (`throttling.PasswordResetIdentifierThrottle`)
**Problem:** Found by the 2026-09-27 security audit. A JSON array body (`["x"]`) made `get_cache_key` call `list.get` (`AttributeError`); on `login/`, a non-string `username` (`5`, `true`, `["a"]`, `{}`) reached `normalize_username`'s `.strip()`. Either way an anonymous caller got a 500 — and the throttle meant to limit them never counted the request.
**Root cause:** DRF runs throttles before the view, so `get_cache_key` sees the raw parsed body, not the serializer's validated data. Both keys assumed a dict of strings.
**Changed files:** `authenticate/throttling.py` (`submitted_identity`), `authenticate/tests/test_views.py`, `docs/API.md`, `docs/INTEGRATION.md`
**Fix summary:** One helper, `submitted_identity(request, field)`, used by both per-name throttles: a body that is not a `Mapping` or a value that is not text gives no key (the throttle then skips, and the serializer answers `VALIDATION_ERROR`); a number is keyed as its text, the way the serializer's `CharField` reads it, so `5` and `"5"` share one bucket and a numeric username cannot sidestep its limit. Booleans are refused, as `CharField` refuses them.
**Contract impact:** None beyond the 500 becoming the documented `VALIDATION_ERROR` (400).
**Tests added/updated:** `test_views.TestThrottleKeysSurviveMalformedBodies` — array bodies and non-text values on both endpoints (with the rates switched on, since the test settings disable them), a numeric username giving an ordinary `AUTH_CREDENTIALS_INVALID`, and a valid username still reaching 429. The array-body and non-string-username cases failed on the pre-fix code.
**Notes for future AI:** Test settings set these throttle rates to `None`, which makes DRF skip `get_cache_key` entirely — a crash there is invisible to every test that does not patch a rate in. The customers reset throttle had the same defect (`customers/docs/DEBUG_HISTORY.md` 2026-09-27).

---

## 2026-09-27 — Creating an account with a malformed username returned a 500

**Endpoint/module:** `POST /api/v1/auth/users/` (`serializers.AccountCreateSerializer`)
**Problem:** Found by the 2026-09-27 security audit. A username such as `a b`, `-dash` or a Devanagari name passed the serializer (a plain `CharField`); the manager's `full_clean` then raised Django's `ValidationError` inside the service, which the view does not catch — a 500 on a superadmin endpoint.
**Root cause:** The model's `validate_username_format` rule was enforced only at the model layer, after the service had started work.
**Changed files:** `authenticate/serializers.py`, `authenticate/tests/test_accounts.py`, `docs/API.md`, `docs/INTEGRATION.md`
**Fix summary:** `AccountCreateSerializer.validate_username` normalizes the value exactly as the manager will (`UserManager.normalize_username`: trimmed, lowercased) and runs `validate_username_format` on it, raising the field error as `VALIDATION_ERROR` (400) with `error.details.username`. Validating the normalized form keeps `" NewAdmin "` valid, as it was.
**Contract impact:** None beyond the 500 becoming the documented `VALIDATION_ERROR`.
**Tests added/updated:** `test_accounts.TestAccountCreate.test_username_breaking_the_format_rule_is_a_validation_error` (failed on the pre-fix code with a 500), `test_username_is_normalized_before_the_format_rule`.
**Notes for future AI:** A model-level validator is not request validation. Any rule `full_clean` enforces must also be in the serializer, or the service turns a client mistake into a server error.

---

## 2026-09-27 — A temporary password and a superadmin without MFA reached the whole staff API

**Endpoint/module:** `authenticate.authentication.SessionBoundJWTAuthentication` (every staff endpoint in every app)
**Problem:** Found by the 2026-09-27 security audit. `must_change_password` and `mfa_enrollment_required` were reported to the client on `login` and `me/` and enforced nowhere. The authenticator set `request.user.must_change_password` and nothing read it. A session opened with a temporary password (which the superadmin knows, and which travels out of band) or by a superadmin with no second factor could call every staff endpoint of every app: catalogue, orders, customers, account management.
**Root cause:** The gate was designed as a client-side redirect ("Frontends force enrollment after the first password change", `SECURITY.md` §9). A client-side gate is not a gate against anyone who calls the API directly.
**Changed files:** `authenticate/authentication.py`, `authenticate/constants.py` (`CredentialSetupStep`, `ALL_CREDENTIAL_SETUP_STEPS`, two error codes), `authenticate/exceptions.py` (`CredentialSetupRequired`), `authenticate/services.py` (`pending_credential_setup`), `authenticate/selectors.py` (`get_session_by_id` annotates `user_has_confirmed_mfa`), `authenticate/views.py` (`allowed_during_credential_setup` on five views), `core/exceptions.py` (a mapped exception may carry its own `error_code`); test fixtures in `authenticate/tests/test_accounts.py`, `test_recovery.py`, `inventory/tests/factories.py`, `core/policy_engine/tests/test_superadmin_enforcement.py` (superadmins given a confirmed authenticator); docs.
**Fix summary:** After its session checks the authenticator asks `services.pending_credential_setup` which step is pending (password change first, then superadmin MFA enrolment) and raises `CredentialSetupRequired` (a DRF `PermissionDenied` carrying `error_code`) unless the view declares that step for the request's method in `allowed_during_credential_setup`. Open: `GET me/`, `logout/`, `password/change/` at both gates; `mfa/enroll/` and `mfa/verify/` at the MFA gate (`verify` returns the backup codes, so nothing else is needed to finish). `refresh/` is public and never sees it. `OptionalStaffJWTAuthentication` treats a gated session as anonymous. The confirmed-device fact is an `Exists` annotation on the session query, so the authenticator stays at two queries. `global_exception_handler` now honours an `error_code` attribute on a mapped DRF exception, so the 403 carries `AUTH_PASSWORD_CHANGE_REQUIRED` / `AUTH_MFA_ENROLLMENT_REQUIRED` in the standard envelope.
**Contract impact:** Behavioural, owner-approved (§28 items 4/5): two new 403 codes on every signed-in staff endpoint outside the allow-lists. No response shape changed. `INTEGRATION.md` §3 documents the gates and what a client does.
**Tests added/updated:** `test_credential_gates.TestPasswordChangeGate`, `TestMfaEnrollmentGate` (a GET in each of authenticate, inventory, orders, company, notifications, audit and policy refused with the right code; the allow-listed endpoints work; the password gate comes first; an enrolled superadmin and an admin without MFA pass), `TestGateInsideTheAuthenticator` (two queries for a superadmin; optional staff auth goes anonymous; a public image route answers a gated token with its public 404). Every refusal case (21, counting subtests) failed on the pre-fix code; the allow-list and pass-through cases are controls and passed on both. Fixtures that act as a superadmin now create a confirmed `TOTPDevice`, since an un-enrolled superadmin is exactly what the gate refuses; no assertion was changed.
**Notes for future AI:** A new staff view is closed at both gates by default; add it to `allowed_during_credential_setup` only if a user needs it to finish a step or to leave. Tests that sign in as a superadmin must give that superadmin a confirmed device (`TOTPDevice(..., confirmed=True)`), or they will meet `AUTH_MFA_ENROLLMENT_REQUIRED`.

---

## 2026-09-27 — MFA enrolment needed no password and left other sessions signed in

**Endpoint/module:** `POST /api/v1/auth/mfa/enroll/`, `POST /api/v1/auth/mfa/verify/` (`services.begin_mfa_enrollment`, `services.confirm_mfa_enrollment`)
**Problem:** Found by the 2026-09-27 security audit. Anyone holding a session of an account without MFA could enrol their own authenticator; from then on they held the second factor and the owner could not sign in (and could not disable it: that needs a code). Every session opened before enrolment, on a password alone, also survived it.
**Root cause:** Enrolment was treated as a harmless self-service step, unlike `mfa/disable` and backup-code regeneration, which both re-check the password.
**Changed files:** `authenticate/serializers.py` (`MfaEnrollSerializer`), `authenticate/services.py` (`begin_mfa_enrollment(user, current_password)`, `confirm_mfa_enrollment(..., current_session_id=...)`, `revoke_other_user_sessions`), `authenticate/views.py`, `authenticate/tests/test_mfa.py` and `test_recovery.py` (enrolment calls pass the password), docs.
**Fix summary:** `mfa/enroll/` requires `current_password`; a wrong one is `AUTH_PASSWORD_INCORRECT` (400), the code `mfa/disable` and regeneration already use, and creates no device. `mfa/verify/` revokes every other active session of the user (`revoked_reason=mfa_change`) inside the confirming transaction and keeps the calling one; `mfa_enabled` records `metadata.sessions_revoked`. The "authenticator added" notice was already sent and is unchanged.
**Contract impact:** `mfa/enroll` request gains a required field (a client sending no body now gets `VALIDATION_ERROR`); `mfa/verify` gains a side effect. Registry version bumps are listed in the completion report.
**Tests added/updated:** `test_credential_gates.TestMfaEnrolRequiresPassword` (missing and wrong password refused with no device created), `TestMfaConfirmSignsOutOtherSessions` (other session revoked with `mfa_change`, current one kept, event metadata; a wrong code revokes nothing). The missing-password, wrong-password and other-session cases failed on the pre-fix code; the right-password and wrong-code cases are controls.
**Notes for future AI:** Any endpoint that changes what proves the account's identity (password, email, second factor) needs the current password, and should decide explicitly what happens to sessions that were opened under the old proof.

---

## 2026-09-27 — Password re-checks after login were unlimited

**Endpoint/module:** `password/change/`, `PATCH me/` (email change), `mfa/enroll/`, `mfa/disable/`, `mfa/backup-codes/` POST (`throttling.PasswordCheckThrottle`, `ProfilePasswordCheckThrottle`)
**Problem:** Found by the 2026-09-27 security audit. Each of these checks the current password on a signed-in session and none was rate limited; axes watches only the login form. A stolen session was an unlimited oracle for the account's password.
**Root cause:** Rate limiting was designed around the unauthenticated endpoints only.
**Changed files:** `authenticate/constants.py` (`THROTTLE_SCOPE_PASSWORD_CHECK`), `authenticate/throttling.py`, `authenticate/views.py`; the `auth_password_check` rate (10/hour) was added to settings by the owner's session.
**Fix summary:** One per-user bucket, `auth_password_check`, shared by the five (spreading guesses across endpoints buys nothing), added on top of the project's default anon/user throttles. `GET` is never counted; on `PATCH me/` only a body with `email` or `current_password` is counted (`ProfilePasswordCheckThrottle`), since only an email change checks the password.
**Contract impact:** `RATE_LIMIT_EXCEEDED` (429, with `Retry-After`) on the five after ten password-checking requests an hour.
**Tests added/updated:** `test_credential_gates.TestPasswordCheckThrottle` (each endpoint's third request is 429 with the rate patched to 2/hour, the bucket is shared, per user, and reads and plain profile edits are not counted). All failed on the pre-fix code.
**Notes for future AI:** The test settings disable this rate; patch `PasswordCheckThrottle.THROTTLE_RATES` to test it, as the other throttle tests do.

---

## 2026-09-27 — Five failed logins from anywhere locked an account everywhere

**Endpoint/module:** `POST /api/v1/auth/login/`, `/admin/login/` (django-axes, `AXES_LOCKOUT_PARAMETERS`)
**Problem:** Found by the 2026-09-27 security audit. `AXES_LOCKOUT_PARAMETERS = ["username", "ip_address"]` is, in axes 8, two independent lockouts: the username alone and the IP alone. Anyone could keep any account, the superadmin's included, locked out by failing five times every cool-off, from any address. `SECURITY.md` §3 described it as a lock on the pair.
**Root cause:** In axes 8 a flat list is a list of alternatives; a combined parameter is a nested list.
**Changed files:** `core/settings/base.py` (the owner's session: `[["username", "ip_address"], "ip_address"]`), `authenticate/tests/test_axes_lockout.py`, `docs/SECURITY.md` §3.
**Fix summary:** The pair locks and an IP alone locks; a username alone never does. No existing test asserted the username-only lockout (`test_views.test_lockout_does_not_leak` fails from one IP and still passes on the pair), so none was changed.
**Contract impact:** None in shape; failures from another address no longer lock you out.
**Tests added/updated:** `test_axes_lockout.TestAxesLockoutParameters` — five failures for one username from IP A leave it usable from IP B (failed under the old setting), the pair still locks, and five failures across usernames lock the IP alone.
**Notes for future AI:** Read `AXES_LOCKOUT_PARAMETERS` as "lock on ANY of these items", each item a field or a nested list of fields combined.

---

## 2026-09-27 — Parallel second-factor attempts each got a guess past the lock

**Endpoint/module:** `authenticate.services.check_second_factor` (login, `mfa/disable`, backup-codes POST)
**Problem:** Five wrong codes are meant to lock the second-factor step for 15 minutes. N requests sent at the same moment with the right password all passed the lock check and each had its code tried, so the limit was really "five per wave of parallel requests". Backup codes (50 bits, ten of them) have no other limit.
**Root cause:** `mfa_locked_until` was read from an unlocked row before the code was verified; only the failure *counter* was updated under `select_for_update`, after the verification. A read-then-decide across two statements, with the lock taken too late to protect the decision.
**Changed files:** `services.py` (`check_second_factor` split into `_check_second_factor_locked` + `_raise_unless_second_factor_passed`; `_record_second_factor_failure` takes the locked row; `_get_or_create_security_state(lock=True)`), `selectors.py` (`get_security_state_for_update`).
**Fix summary:** One transaction holds the `UserSecurityState` row lock across the lock check, the verification and the failure count. Requests for one account are served one at a time; one queued behind the failure that locks the step reads the lock and is refused before its code is tried. The refusal is raised after the transaction commits, so the count (and django-otp's own throttle write) is never rolled back.
**Contract impact:** None in shape. `AUTH_MFA_LOCKED` now holds against parallel requests.
**Tests added/updated:** `test_session_hardening.SecurityStateMutexTests.test_second_factor_check_reads_the_lock_under_the_row_lock` (SQLite: the lock is requested, inside the service's own transaction; red before, green after). `test_transaction_safety.ConcurrentSecondFactorLockTests` (PostgreSQL only: the real race, a right backup code queued behind the locking failure is refused with `MfaLockedError` and stays unspent).
**Notes for future AI:** Lock the row *before* reading the field that decides, not before writing the field that records. SQLite cannot show this bug or its fix; the PostgreSQL stage is where it is proven.

---

## 2026-09-27 — Two logins at once broke the device cap or crashed with a 500

**Endpoint/module:** `authenticate.services.issue_session` (login; every caller of `issue_session`)
**Problem:** Two simultaneous logins from two new devices both passed the `AUTH_MAX_ACTIVE_DEVICES` count and both inserted, leaving the account over the cap. Two simultaneous first logins from one device both inserted an active session for that device, violating `uniq_active_session_per_device`: an `IntegrityError`, answered as a 500.
**Root cause:** `issue_session` locked the user's *existing* active session rows. On a first login there are none, and a new device adds a row nobody had locked, so the lock serialized nothing in exactly the cases that mattered.
**Changed files:** `services.py` (`issue_session` takes the security-state row lock first; `_issue_session_locked` holds the rest), `selectors.py` (`get_active_sessions_for_user_for_update`).
**Fix summary:** The `UserSecurityState` row (one per account) is the per-user mutex: taken before anything is counted, so the second login waits, then sees the first one's committed session: it is refused at the cap, or it replaces the same device's session as a re-login does. Lock order is security state, then sessions, the same order as the password-change and block paths, so no deadlock cycle is introduced.
**Contract impact:** None in shape. A race that answered 500 now answers as a sequential login would.
**Tests added/updated:** `test_session_hardening.SecurityStateMutexTests.test_issue_session_takes_the_per_user_lock` (SQLite, red before, green after). `test_transaction_safety.ConcurrentLoginSessionTests` (PostgreSQL only): two new devices at a cap of one give one session and one `DeviceLimitError`; two first logins from one device give one active session and no `IntegrityError`.
**Notes for future AI:** `select_for_update` on a filter locks the rows that match now, never the rows about to be inserted. To serialize "count, then insert", lock a row that already exists for the owner.

---

## 2026-09-27 — A login refused for the device limit still spent its backup code

**Endpoint/module:** `authenticate.services.login`
**Problem:** A login carrying a valid backup code from a new device, on an account at the device cap, answered `AUTH_DEVICE_LIMIT_REACHED` but had already spent the code (and audited `backup_code_used`, and queued the "a backup code was used" mail). The user lost one of ten codes for a login that opened no session.
**Root cause:** `check_second_factor` spent the code in its own statement before `issue_session` counted devices; the two were not in one transaction.
**Changed files:** `services.py` (`login`).
**Fix summary:** The second factor and `_issue_session_locked` run in one transaction under the per-user lock. A savepoint is taken before the second factor; a `DeviceLimitError` rolls back to it, so the spend is undone. The `backup_code_used` event and notice are written only after a session exists. A wrong code still commits its failure count, since nothing is rolled back on that path. The authenticator (not the device count) is still checked first, so the device-limit answer is never given to someone without a valid second factor.
**Contract impact:** None in shape; the documented `AUTH_DEVICE_LIMIT_REACHED` no longer costs a code.
**Tests added/updated:** `test_recovery.BackupCodeTests.test_a_device_limit_refusal_does_not_spend_the_backup_code` (red before: 9 codes left; green: 10, and the same code then works).
**Notes for future AI:** When one request spends a single-use credential and can still fail afterwards, the spend and every later refusal belong in one transaction, or the spend happens last.

---

## 2026-09-27 — Revoking other devices signed this one out of refresh; self-revocation wrote no audit event

**Endpoint/module:** `POST /api/v1/auth/sessions/revoke/` (`OwnSessionRevokeView`, `services.revoke_own_sessions`)
**Problem:** The view cleared the refresh cookie on every call. With `others_only: true`, or the `session_id` of another device, the calling session stayed active but lost its refresh credential, so the user was signed out at the next access-token expiry. The administrative variant (`users/<id>/sessions/revoke/`) wrote `session_revoked`; the self-service one wrote nothing.
**Root cause:** The view had no way to know which sessions were revoked, so it cleared unconditionally. The audit call was simply never added to the self-service path.
**Changed files:** `services.py` (`revoke_own_sessions` returns `(count, current_revoked)` and records `session_revoked`), `views.py` (`OwnSessionRevokeView` clears the cookie only when `current_revoked`).
**Fix summary:** The cookie is cleared only when the calling session is among those revoked. The service writes `session_revoked` with `actor=subject=user`, `reason=self_revoked`, `metadata={count, scope}` — counts and a scope word only, no ids or tokens.
**Contract impact:** Behaviour fix on `authenticate.session.revoke`: the cookie survives when this session does. No shape change.
**Tests added/updated:** `test_accounts.TestOwnSessions` — `test_revoking_other_sessions_keeps_the_refresh_cookie`, `test_revoking_one_other_session_keeps_the_refresh_cookie` and `test_self_revocation_is_audited` (red before), `test_revoking_the_current_session_clears_the_refresh_cookie` and `test_revoking_all_sessions_clears_the_refresh_cookie` (guards).
**Notes for future AI:** A view that clears client credentials must learn from the service whether the credential died; it cannot infer it from the request.

---

## 2026-09-27 — A superadmin-supplied password on account creation was never strength-checked

**Endpoint/module:** `POST /api/v1/auth/users/` (`services.create_managed_account`)
**Problem:** `POST users/` with `password: "password"` created an admin account with that password. The administrative reset endpoint refused the same value with `AUTH_PASSWORD_WEAK`.
**Root cause:** `create_managed_account` passed the password straight to `create_account`; `validate_password_strength` was called only in `admin_reset_password`, `change_own_password` and the reset confirm.
**Changed files:** `services.py` (`create_managed_account` validates against an unsaved `User` carrying the new username, names and email, so the similarity validator can compare them), `views.py` (`AccountListCreateView.post` maps the error to `AUTH_PASSWORD_WEAK`).
**Fix summary:** A supplied (or generated) password must pass Django's validators before anything is written. The existing code `AUTH_PASSWORD_WEAK` (400, `error.details.password`) is returned, as on `reset-password`.
**Contract impact:** `authenticate.user.create` gains the documented error `AUTH_PASSWORD_WEAK` (400). No shape change.
**Tests added/updated:** `test_accounts.TestAccountCreate.test_a_weak_supplied_password_is_refused` (red before: 201), `test_a_strong_supplied_password_is_accepted_and_not_echoed`.
**Notes for future AI:** Every path that sets a password must call `validate_password_strength`; grep for `set_password` and `create_user(` when adding one.

---

## 2026-09-27 — Staff email lookups could not use their index and missed mixed-case addresses; `me/` and `login/` re-queried loaded state

**Endpoint/module:** `selectors.email_in_use`, `selectors.get_user_by_login_identifier`; `CurrentUserSerializer` on `me/` and `login/`
**Problem:** (1) Both lookups filtered `email = <lowered value>`. The only index on the column, `uniq_user_email_ci`, is on `LOWER(email) WHERE NOT (email = '')`, so PostgreSQL could not use it; and an address stored in mixed case (the Django admin saves it as typed) was not found, so the uniqueness pre-check passed and the insert hit the constraint instead. (2) Rendering the User shape asked `has_confirmed_mfa` twice (`mfa_enabled`, then `mfa_enrollment_required`) and lazily loaded `security_state`: up to three extra queries on every `me/` and `login/`, although the authenticator and the login service already held both answers.
**Root cause:** (1) The query was written against the column, not against the index expression and predicate. (2) The serializer had no way to receive values the caller had already computed, except the account list's `has_mfa` annotation.
**Changed files:** `selectors.py` (`_users_with_email_key`, `_email_key_match`), `services.py` (`attach_security_profile`; `login` computes the MFA flag once), `authentication.py` (attaches the joined security state and the `Exists` flag to `request.user`), `serializers.py` (comment).
**Fix summary:** (1) Both lookups filter `Lower("email") = <value>` and `NOT (email = '')`, exactly the index's expression and predicate. (2) Login and the authenticator cache `has_mfa` and `security_state` on the user they return; the serializer already preferred `has_mfa`, and the cached reverse one-to-one needs no query.
**Contract impact:** None.
**Tests added/updated:** `test_recovery.EmailChangeTests.test_email_lookups_use_the_case_insensitive_index_expression` (red before: a mixed-case address not found); `test_accounts.TestCurrentUserShapeQueryCount` (red before: 2 device queries on `me/`, 4 on `login/`; now 0 and 1); `test_transaction_safety.EmailLookupIndexTests` (PostgreSQL only: `EXPLAIN` with sequential scans off names `uniq_user_email_ci` for `email_in_use`; the reset-identifier lookup is checked to repeat the index expression and predicate, since its plan is a statistics-free tie).
**Notes for future AI:** A functional or partial index is used only by a query that repeats its expression and implies its predicate. Copy both from the migration. The first Postgres run of `EmailLookupIndexTests` then showed the reset-identifier lookup still walking the primary key: `username = x OR LOWER(email) = x` combined with `.first()`'s `ORDER BY id LIMIT 1`. It now does one lookup per form (email when the identifier has an "@", which a username cannot contain, then username as a fallback), each an unordered `[:1]` on a unique key. `.first()` on a unique-key lookup adds an ordering the planner may satisfy by walking the primary key; avoid it where the index matters.
