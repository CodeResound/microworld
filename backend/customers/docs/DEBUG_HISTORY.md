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

