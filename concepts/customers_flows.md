# FLOWS — Customers

**Owner app:** `customers`
**Updated:** 2026-12-08
**Purpose:** The user-flow binding layer for the customers app — connects the product intent in
`concepts/customers.txt` to the callable endpoints in `backend/customers/docs/INTEGRATION.md`.
Authored and updated by the backend author in the same commit as any endpoint change (CLAUDE.md §36).

---

## Flow: Register & sign in

- **Actor:** Visitor → Customer
- **Goal:** Create an account, prove the email, sign in, and hold a self-refreshing session on this device.
- **Entry point:** Store / Auth screens

**Steps:**

1. **Store / Auth screens (register)** — submit email + password + name →
   `POST /api/v1/customers/register/` (`customers.customer.register`)
   - **Requires state:** none (public; throttled 10/hour/IP).
   - **Side effects:** always 202 — a new address gets an account and a verification link; an address that already has an account gets a "you already have an account" email instead **(cross-app: notifications)**. Show "check your email" either way; never say which.
   - *Failure — `CUSTOMERS_PASSWORD_WEAK`:* inline field error listing the validator messages (min length 12).
2. **Store / Verify email** (`/verify-email#token=…`) — read and clear the fragment, then confirm →
   `POST /api/v1/customers/verify-email/` (`customers.customer.verify_email`)
   - **Requires state:** a live link (24 hours). Optional here: the login code in step 4 also verifies the address.
   - **Side effects:** the email is verified — checkout is now allowed **(cross-app: orders)**.
   - *Failure — `CUSTOMERS_TOKEN_INVALID`:* "this link no longer works" — sign in and use "Resend verification email".
3. **Store / Auth screens (login)** — submit credentials with this device's stable `device_id` →
   `POST /api/v1/customers/login/` (`customers.session.login`)
   - **Requires state:** a registered, unblocked account outside its lockout window; a JSON body; in staging/production an allowed `Origin` (the browser sends it — call with credentials included).
   - **Side effects:** on a trusted device, a session (see step 4's side effects); otherwise a 6-digit code is emailed **(cross-app: notifications)** and the answer is 401 `CUSTOMERS_OTP_REQUIRED` with `error.details.challenge_id` — go to step 4. A wrong password increments the lockout counter — for an email with no account too, which locks the same way.
   - *Failure — `CUSTOMERS_CREDENTIALS_INVALID`:* generic inline error — never reveal whether the email exists.
   - *Failure — `CUSTOMERS_ACCOUNT_LOCKED` / `CUSTOMERS_OTP_RATE_LIMITED` (429):* blocking "too many attempts" state; for the lock, show when it ends from `error.details.locked_until`. The lock is also returned for an address with no account, so word it without implying the account exists ("sign-in for this email is paused until …").
   - *Failure — `CUSTOMERS_ACCOUNT_BLOCKED`:* blocking state with a support contact path — retrying will not help.
   - *Failure — `CUSTOMERS_ORIGIN_NOT_ALLOWED` (403) / `UNSUPPORTED_MEDIA_TYPE` (415):* a deployment or client bug (the storefront origin is not allow-listed, or the body is not JSON) — log it; do not retry.
   - *Failure — `CUSTOMERS_SESSION_CONFLICT` (409):* another sign-in on this device collided — retry once.
4. **Store / Auth screens (code)** — enter the emailed code, with a "trust this device for 90 days" checkbox →
   `POST /api/v1/customers/login/verify/` (`customers.session.verify_code`); "send a new code" → `POST /api/v1/customers/login/resend/` (`customers.session.resend_code`)
   - **Requires state:** the challenge from step 3, on the same `device_id`, within 10 minutes; like step 3, a JSON body and (staging/production) an allowed `Origin`.
   - **Side effects:** session issued (a 6th device evicts the least-recently-used one); `last_login_at` stamped; the lockout counter reset; a `login` activity event; the email verified; with the checkbox, the device is trusted (a cookie in staging/production).
   - *Failure — `CUSTOMERS_OTP_INVALID`:* let them retype. *`CUSTOMERS_CHALLENGE_INVALID`:* back to step 3.
   - *Failure — `CUSTOMERS_OTP_RATE_LIMITED` (429) on "send a new code":* a code is resent at most 3 times and every resend counts toward the 5 codes an hour — hide the link and let them retype or try later.
5. **(background, any screen)** — access token expired (401) →
   `POST /api/v1/customers/refresh/` (`customers.session.refresh`)
   - **Requires state:** a live session (within 12 hours of its last use and 7 days of sign-in); in staging/production the refresh cookie and an allowed `Origin`.
   - **Side effects:** the old refresh token is retired and replaced. The 7-day limit runs from sign-in and refreshing never extends it — a week after sign-in the shopper signs in again.
   - *Failure — `CUSTOMERS_REFRESH_INVALID` / `CUSTOMERS_REFRESH_REUSED`:* clear stored tokens, redirect to Store / Auth screens (login). `REUSED` means a token already rotated was sent again (possible theft — every session of that sign-in is ended); a token from a signed-out or expired session is just `INVALID`.
6. **Store / Account** — sign out →
   `POST /api/v1/customers/logout/` (`customers.session.logout`)
   - **Requires state:** a valid customer access token.
   - **Side effects:** this device's session and refresh token are revoked server-side; other devices stay signed in.
   - *Failure:* none worth surfacing — clear local tokens regardless.

## Flow: Recover a forgotten password

- **Actor:** A signed-out customer
- **Goal:** Choose a new password from their inbox.
- **Entry point:** Store / Auth screens → "Forgot password?"

**Steps:**

1. **Store / Forgot password** — submit the email →
   `POST /api/v1/customers/password/reset/` (`customers.customer.reset_password_request`)
   - **Requires state:** none.
   - **Side effects:** always 202; an active account with that email is emailed a 30-minute link **(cross-app: notifications)**. Show the same confirmation whatever happens.
2. **Store / Reset password** (`/reset-password#token=…`) — read and clear the fragment; submit a new password →
   `POST /api/v1/customers/password/reset/confirm/` (`customers.customer.reset_password_confirm`)
   - **Requires state:** a live link.
   - **Side effects:** every device signed out and forgotten, lockout cleared, email verified, a pending email change cancelled, a "password changed" notice.
   - *Failure — `CUSTOMERS_PASSWORD_WEAK`:* inline; the same link can be retried. *`CUSTOMERS_TOKEN_INVALID`:* offer step 1 again.
3. Sign in (Register & sign in, step 3 — a code is asked, since trusted devices were forgotten).

## Flow: Manage identity

- **Actor:** Customer
- **Goal:** Keep profile, consents, addresses, and the password current — with every consent change on the record.
- **Entry point:** Store / Account

**Steps:**

1. **Store / Account (profile + preferences form)** — load →
   `GET /api/v1/customers/me/` (`customers.customer.me`)
   - **Requires state:** a valid customer access token.
   - **Side effects:** none.
2. **Store / Account (profile + preferences form)** — save edits, including newsletter/marketing toggles and preferred channel →
   `PATCH /api/v1/customers/me/` (`customers.customer.update_me`)
   - **Requires state:** a valid customer access token (`email` is read-only here — it changes in the Account security flow).
   - **Side effects:** each actually-changed consent field appends a `consent_changed` activity event with from/to values, the IP and the consent wording version (provable opt-in). The newsletter toggle governs product announcements; turning it off also cancels any announcement email still queued **(cross-app: notifications)**, and each announcement's footer links to a one-click unsubscribe (Unsubscribe from product news, `concepts/notifications_flows.md`).
   - *Failure — `VALIDATION_ERROR`:* inline field errors from `error.details`.
3. **Store / Account (address book)** — list, add, edit, set defaults, delete →
   `GET /api/v1/customers/me/addresses/` (`customers.address.list`),
   `POST /api/v1/customers/me/addresses/` (`customers.address.create`),
   `PATCH /api/v1/customers/me/addresses/<id>/` (`customers.address.update`),
   `DELETE /api/v1/customers/me/addresses/<id>/` (`customers.address.delete`)
   - **Requires state:** a valid customer access token; create requires < 10 addresses.
   - **Side effects:** the first address becomes both defaults automatically; toggling a default on moves the flag off the previous holder; deleting promotes nothing (a default may end up unset — surface that in the UI).
   - *Failure — `CUSTOMERS_ADDRESS_LIMIT_REACHED`:* blocking dialog — delete one first.
   - *Failure — `NOT_FOUND`:* the row vanished (another tab deleted it) — refresh the list.
4. **Store / Account (change password)** — submit current + new password →
   `POST /api/v1/customers/me/password/` (`customers.customer.change_password`)
   - **Requires state:** a valid customer access token; the current password; fewer than 10 password re-checks this hour (shared with change email and delete account).
   - **Side effects:** **every session on every device is revoked** — clear local tokens and route to Store / Auth screens (login) on success.
   - *Failure — `CUSTOMERS_PASSWORD_INCORRECT`:* inline error on the current-password field.
   - *Failure — `CUSTOMERS_PASSWORD_WEAK`:* inline error on the new-password field.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* "too many attempts, try again later" for `Retry-After` seconds.

## Flow: Account security — email, devices, codes, deletion

- **Actor:** Customer
- **Goal:** Keep the email current and proven, control which devices skip the code, and leave for good if they choose.
- **Entry point:** Store / Account → Security

**Steps:**

1. **Security** — "Resend verification email" (shown while `email_verified` is false or `pending_email` is set) →
   `POST /api/v1/customers/me/verify-email/resend/` (`customers.customer.resend_verification`)
   - *Failure — `CUSTOMERS_EMAIL_NOTHING_TO_VERIFY`:* hide the button.
2. **Security** — change email (new address + current password) →
   `POST /api/v1/customers/me/email/` (`customers.customer.change_email`)
   - **Side effects:** the address shows as pending; the new address gets a link (or, if taken, a notice — the response is the same); a verified old address gets a "this wasn't me" link **(cross-app: notifications)**. The link finishes it through `customers.customer.verify_email`.
   - *Failure — `CUSTOMERS_PASSWORD_INCORRECT`:* inline on the password field.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* 5 email changes an hour, or 10 password re-checks shared with change password and delete account — "try again later" for `Retry-After` seconds.
3. **Store / Revert email** (`/revert-email#token=…`, opened from the old inbox) — explain the effect, then →
   `POST /api/v1/customers/email/revert/` (`customers.customer.revert_email`)
   - **Side effects:** old address restored, every device signed out and forgotten, password voided — send them to Recover a forgotten password.
   - *Failure — `CUSTOMERS_TOKEN_INVALID`:* the link expired (7 days), was used, or the change is settled — the new address was verified and the password changed after the email change; then only the store can help.
4. **Security** — trusted devices list with "forget" →
   `GET /api/v1/customers/me/devices/` (`customers.trusted_device.list`), `DELETE /api/v1/customers/me/devices/<id>/` (`customers.trusted_device.delete`)
4a. **Security** — "Where you're signed in" list (mark the `is_current` row "this device") with "sign out" per row and "sign out everywhere else" →
   `GET /api/v1/customers/me/sessions/` (`customers.session.list`), `DELETE /api/v1/customers/me/sessions/<id>/` (`customers.session.sign_out`), `POST /api/v1/customers/me/sessions/revoke-others/` (`customers.session.sign_out_others`)
   - **Side effects:** signed-out devices get 401 on their next call. Signing out the current row is a logout — drop local tokens and go to sign-in. Re-read the list after each action (session ids change on refresh).
   - *Failure — `NOT_FOUND`:* the session already ended — refresh the list.
5. **Security** — "Always ask for a code" toggle → `POST /api/v1/customers/me/security/otp/` (`customers.customer.request_otp_setting`) → code screen → `POST /api/v1/customers/me/security/otp/confirm/` (`customers.customer.confirm_otp_setting`)
   - *Failure — `CUSTOMERS_OTP_INVALID` / `CUSTOMERS_CHALLENGE_INVALID`:* retype / start again.
6. **Security** — "Delete my account" (password) → `POST /api/v1/customers/me/delete/` (`customers.customer.request_deletion`) → code screen → `POST /api/v1/customers/me/delete/confirm/` (`customers.customer.confirm_deletion`)
   - **Requires state:** no open order and no money owed either way **(cross-app: orders)** — checked again at confirm, under a lock that also covers an order being placed at that moment.
   - **Side effects:** the account is anonymized, every session ends; orders and reviews stay (as "Former customer"); audit event **(cross-app: audit)**. Drop all local tokens.
   - *Failure — `CUSTOMERS_DELETION_BLOCKED` (409):* list `error.details.order_numbers` and explain they must finish or be settled first.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429), first step:* 10 password re-checks this hour (shared with change password and change email) — "try again later".

## Flow: Wishlist

- **Actor:** Customer
- **Goal:** Bookmark products from anywhere in the store and come back to them with live price/availability.
- **Entry point:** Store / Product detail (owned by inventory)

**Steps:**

1. **Store / Product detail** — tap the wishlist heart on a published product →
   `POST /api/v1/customers/me/wishlist/` (`customers.wishlist_item.create`)
   - **Requires state:** logged-in customer; the product is on the storefront — published, with an active brand, category and department **(cross-app: inventory** — product id from `inventory.storefront.detail`**)**. Send `variant` too when the shopper picked one, so it can go straight to the cart later.
   - **Side effects:** a `wishlist_added` activity event is appended. To set the heart when the page opens, read `GET /api/v1/customers/me/wishlist/?product=<id>` (`customers.wishlist_item.list`) instead of the whole list.
   - *Failure — `CUSTOMERS_WISHLIST_DUPLICATE`:* treat as success — show the filled heart.
   - *Failure — `CUSTOMERS_WISHLIST_PRODUCT_UNAVAILABLE`:* disable the heart — the product left the storefront.
   - *Failure — `CUSTOMERS_WISHLIST_VARIANT_INVALID`:* the picked variant is no longer on sale — save the product instead.
2. **Store / Account (wishlist grid)** — load →
   `GET /api/v1/customers/me/wishlist/` (`customers.wishlist_item.list`)
   - **Requires state:** logged-in customer.
   - **Side effects:** none. Each row embeds an inventory ProductCard; tap-through navigates by the card's `slug` to `inventory.storefront.detail` **(cross-app: inventory)**. "Add to cart" posts the row's `variant`, or the card's `default_variant` when it is null, to `orders.cart_item.create` **(cross-app: orders)**. Only products still on the storefront are listed; a hidden one is kept and comes back if the product returns, so no "may be unavailable" warning is needed. A card's `deal` (or null) shows a live campaign price exactly as on the catalogue grid **(cross-app: promotions**, via inventory**)**.
3. **Store / Account (wishlist grid)** — remove an item →
   `DELETE /api/v1/customers/me/wishlist/<id>/` (`customers.wishlist_item.delete`)
   - **Requires state:** the item belongs to the caller.
   - **Side effects:** a `wishlist_removed` activity event is appended.
   - *Failure — `NOT_FOUND`:* already gone — refresh the grid.

## Flow: Back in stock

- **Actor:** Customer
- **Goal:** Be told once when an out-of-stock variant can be bought again.
- **Entry point:** Store / Product detail (owned by inventory) — a variant whose `availability` is `out_of_stock`

**Steps:**

1. **Store / Product detail** — tap "Notify me" on the out-of-stock variant →
   `POST /api/v1/customers/me/stock-alerts/` (`customers.stock_alert.create`)
   - **Requires state:** logged-in customer with a **verified email**; the variant is on sale and out of stock **(cross-app: inventory** — variant id from `inventory.storefront.detail`**)**.
   - **Side effects:** none now. Show "We'll email you".
   - *Failure — `CUSTOMERS_STOCK_ALERT_EMAIL_UNVERIFIED` (403):* offer the verification resend (Account security flow).
   - *Failure — `CUSTOMERS_STOCK_ALERT_DUPLICATE`:* treat as success.
   - *Failure — `CUSTOMERS_STOCK_ALERT_IN_STOCK`:* refresh the product; offer "Add to cart".
2. **(background)** — the variant is restocked; within about 30 minutes the customer gets one email **(cross-app: notifications)** linking to the product page, and the alert shows `notified_at`.
3. **Store / Account ("stock alerts" list)** — review or remove alerts →
   `GET /api/v1/customers/me/stock-alerts/` (`customers.stock_alert.list`), `DELETE /api/v1/customers/me/stock-alerts/<id>/` (`customers.stock_alert.delete`)
   - *Failure — `NOT_FOUND`:* already removed — refresh the list.

## Flow: Review

- **Actor:** Customer (author) — moderation is the "Review moderation" flow below
- **Goal:** Rate and review a product; see it reach the public product page once approved; edit knowing it re-enters moderation.
- **Entry point:** Store / Product detail (owned by inventory) — the "write a review" box plugs in there

**Steps:**

1. **Store / Product detail (write-a-review box)** — submit rating + text →
   `POST /api/v1/customers/me/reviews/` (`customers.review.create`)
   - **Requires state:** logged-in customer; the product is on the storefront **(cross-app: inventory)**; no existing review by this customer for this product.
   - **Side effects:** the review enters the moderation queue as `pending` (invisible publicly); a `review_submitted` activity event is appended. Show a "pending review" notice in place of the box.
   - *Failure — `CUSTOMERS_REVIEW_DUPLICATE`:* open the existing review in edit mode instead — `GET /api/v1/customers/me/reviews/?product=<id>` (`customers.review.list_own`) returns just that one. The product page can load it the same way up front to show "your review".
   - *Failure — `CUSTOMERS_REVIEW_PRODUCT_UNAVAILABLE`:* hide the box — the product left the storefront.
2. **Store / Account ("my reviews" list)** — check status and any rejection note →
   `GET /api/v1/customers/me/reviews/` (`customers.review.list_own`)
   - **Requires state:** logged-in customer.
   - **Side effects:** none. `status` badges: `pending` / `published` / `rejected`; a rejection's `moderation_note` renders here.
3. **Store / Account ("my reviews" list)** — edit (rework a rejection, or amend a published review) →
   `PATCH /api/v1/customers/me/reviews/<id>/` (`customers.review.update`)
   - **Requires state:** the review belongs to the caller.
   - **Side effects:** **resets to `pending`** — leaves the public page if it was published; prior verdict and note cleared; `is_edited` set. Warn before saving an edit to a published review.
   - *Failure — `VALIDATION_ERROR`:* inline field errors (rating 1–5, body ≤ 2000).
4. **Store / Account ("my reviews" list)** — delete →
   `DELETE /api/v1/customers/me/reviews/<id>/` (`customers.review.delete`)
   - **Requires state:** the review belongs to the caller.
   - **Side effects:** leaves the public list and the rating aggregate immediately; frees the one-review-per-product slot.
5. **Store / Product detail (review list)** — any visitor reads the published reviews + star summary →
   `GET /api/v1/customers/public/reviews/?product=<id>` (`customers.review.list_public`)
   - **Requires state:** none (public; paginated; `meta.rating` feeds the star summary and `meta.rating.breakdown` the 5-to-1 bars). Sort with `?ordering=highest|lowest`, filter with `?rating=` (tapping a bar); show a "Verified buyer" badge where `is_verified_purchase` is true **(from: orders — delivered orders)**.
   - **Side effects:** none.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* back off for `Retry-After` seconds.

## Flow: Track & recall activity

- **Actor:** Customer
- **Goal:** Let the store remember what the shopper looked at, and show it back as "recently viewed".
- **Entry point:** Store / Product detail (owned by inventory)

**Steps:**

1. **Store / Product detail** — on view, fire a beacon (logged-in shoppers only; anonymous browsing is never tracked) →
   `POST /api/v1/customers/me/activity/` (`customers.activity_event.track`) with `event_type=product_viewed`
   - **Requires state:** logged-in customer; the product exists and is on the storefront **(cross-app: inventory)** — a hidden one answers `NOT_FOUND`, which the beacon ignores.
   - **Side effects:** one append-only activity event (also feeds the admin timeline). Fire-and-forget.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* drop the beacon silently — never queue or retry.
2. **Store / Search results** — on search submit, the same beacon with `event_type=product_searched` + the query →
   `POST /api/v1/customers/me/activity/` (`customers.activity_event.track`)
   - **Requires state:** logged-in customer.
   - **Side effects:** as above.
   - *Failure — `VALIDATION_ERROR`:* a missing `search_query` — client bug, log locally.
3. **Store / Account** (and the storefront home) — render the recently-viewed strip →
   `GET /api/v1/customers/me/recently-viewed/` (`customers.activity_event.recently_viewed`)
   - **Requires state:** logged-in customer with prior `product_viewed` events.
   - **Side effects:** none. Up to 20 distinct products, newest first, as inventory ProductCards — tap-through by `slug` **(cross-app: inventory)**; only products still on the storefront are listed, so every card links to a live detail page.

## Flow: Admin oversight

- **Actor:** Admin
- **Goal:** Find a customer, understand their account and behaviour, and block/restore with a reason on record.
- **Entry point:** Admin / Customer list

**Steps:**

1. **Admin / Customer list** — search by name/email/phone, filter by status →
   `GET /api/v1/customers/admin/?q=<term>&status=<active|blocked>` (`customers.customer.list`)
   - **Requires state:** an administrator (`is_staff`) token.
   - **Side effects:** none. Paginated; name search is typo-tolerant. `status=blocked` lists accounts staff blocked; deleted accounts are not among them.
2. **Admin / Customer profile** — open a row: identity card, consents, read-only address book →
   `GET /api/v1/customers/admin/<id>/` (`customers.customer.read`)
   - **Requires state:** an administrator token.
   - **Side effects:** none. `blocked_reason` renders on the identity card when set.
   - *Failure — `NOT_FOUND`:* stale row — refresh the list.
3. **Admin / Customer profile (activity timeline)** — load the behavioural timeline →
   `GET /api/v1/customers/admin/<id>/activity/` (`customers.activity_event.list`)
   - **Requires state:** an administrator token.
   - **Side effects:** none. Paginated, newest first; `metadata` carries consent from/to detail.
   - The same profile's order figures and reviews come from two more reads:
     - `GET /api/v1/orders/admin/reports/customers/<id>/` (`orders.report.customer_stats`) **(cross-app: orders)** for order count, spend and last order;
     - `GET /api/v1/customers/admin/reviews/?customer=<id>&status=all` (`customers.review.moderation_queue`) for every review this customer wrote.
     - `GET /api/v1/customers/admin/<id>/wishlist/` (`customers.wishlist_item.list_admin`) for the products they saved.
   - A deleted account shows as "Former customer" with `deleted_at` set; block and restore answer `CUSTOMERS_CUSTOMER_DELETED`.
4. **Admin / Customer profile (block/restore action)** — block with a reason →
   `POST /api/v1/customers/admin/<id>/block/` (`customers.customer.block`)
   - **Requires state:** the customer is currently active; a non-empty reason.
   - **Side effects:** every customer session revoked (signed out everywhere within seconds); login/refresh refused with `CUSTOMERS_ACCOUNT_BLOCKED`; a central audit event is emitted **(cross-app: audit)**.
   - *Failure — `CUSTOMERS_CUSTOMER_ALREADY_BLOCKED`:* refresh the profile — someone got there first.
5. **Admin / Customer profile (block/restore action)** — restore →
   `POST /api/v1/customers/admin/<id>/restore/` (`customers.customer.restore`)
   - **Requires state:** the customer is currently blocked; an optional reason of at most 255 characters.
   - **Side effects:** block reason and login-lockout state cleared (the customer logs in fresh — no sessions resurrected); audit event **(cross-app: audit)**.
   - *Failure — `CUSTOMERS_CUSTOMER_NOT_BLOCKED`:* refresh the profile.

## Flow: Review moderation

- **Actor:** Admin
- **Goal:** Work the pending-review queue so only vetted reviews reach the storefront, with reasons on record.
- **Entry point:** Admin / Review moderation queue

**Steps:**

1. **Admin / Review moderation queue** — load pending reviews with product + customer context →
   `GET /api/v1/customers/admin/reviews/` (`customers.review.moderation_queue`)
   - **Requires state:** an administrator token.
   - **Side effects:** none. Oldest first (work the backlog); `?status=published|rejected` revisits past verdicts. A row with `is_edited` shows `edited_at`: the text changed after the customer first wrote it. Keep each row's `updated_at` — the decision in step 2 sends it back.
   - *Failure — `VALIDATION_ERROR`:* bad `?status=` value — fix the filter control.
2. **Admin / Review moderation queue** — approve, or reject with a note →
   `POST /api/v1/customers/admin/reviews/<id>/moderate/` (`customers.review.moderate`)
   - **Requires state:** the review is `pending` and unchanged since the queue row was read: send `expected_updated_at` = that row's `updated_at`.
   - **Side effects:** approve → `published`, instantly visible on the product page's review list and rating aggregate; reject → `rejected`, note shown to the author in their "my reviews" list (the slot stays occupied). Audit event either way **(cross-app: audit)**.
   - *Failure — `CUSTOMERS_REVIEW_STATUS_INVALID`:* the review was already moderated — refresh the queue.
   - *Failure — `CUSTOMERS_REVIEW_CHANGED` (409):* the author edited the review after you read it — reload the row and decide on what it now says.

---

## Endpoint coverage

| `permission_key` | `METHOD /path` | Used by flow(s) | Notes |
|------------------|----------------|-----------------|-------|
| `customers.customer.register` | `POST /api/v1/customers/register/` | Register & sign in | PUBLIC; always 202; 10/hour/IP |
| `customers.session.login` | `POST /api/v1/customers/login/` | Register & sign in | PUBLIC; JSON only; `Origin` in staging/production; tokens on a trusted device, else `CUSTOMERS_OTP_REQUIRED`; lockout 5/15min per address, with or without an account |
| `customers.session.verify_code` | `POST /api/v1/customers/login/verify/` | Register & sign in | PUBLIC; JSON only; `Origin` in staging/production; optional 90-day device trust |
| `customers.session.resend_code` | `POST /api/v1/customers/login/resend/` | Register & sign in | PUBLIC; 3 resends per code, each counts toward 5 codes an hour |
| `customers.customer.verify_email` | `POST /api/v1/customers/verify-email/` | Register & sign in; Account security | PUBLIC; link token |
| `customers.customer.reset_password_request` | `POST /api/v1/customers/password/reset/` | Recover a forgotten password | PUBLIC; always 202 |
| `customers.customer.reset_password_confirm` | `POST /api/v1/customers/password/reset/confirm/` | Recover a forgotten password | PUBLIC; signs out everywhere |
| `customers.customer.revert_email` | `POST /api/v1/customers/email/revert/` | Account security | PUBLIC; voids the password; the link lapses once the change is verified and the password changed after it |
| `customers.customer.resend_verification` | `POST /api/v1/customers/me/verify-email/resend/` | Account security | 202 |
| `customers.customer.change_email` | `POST /api/v1/customers/me/email/` | Account security | Pending until verified; 5/hour and the shared 10/hour password re-check budget |
| `customers.trusted_device.list` | `GET /api/v1/customers/me/devices/` | Account security | |
| `customers.trusted_device.delete` | `DELETE /api/v1/customers/me/devices/<id>/` | Account security | |
| `customers.session.list` | `GET /api/v1/customers/me/sessions/` | Account security | `is_current` marks this device |
| `customers.session.sign_out` | `DELETE /api/v1/customers/me/sessions/<id>/` | Account security | The current one = logout |
| `customers.session.sign_out_others` | `POST /api/v1/customers/me/sessions/revoke-others/` | Account security | Returns `{ revoked }` |
| `customers.customer.request_otp_setting` | `POST /api/v1/customers/me/security/otp/` | Account security | Emails a code |
| `customers.customer.confirm_otp_setting` | `POST /api/v1/customers/me/security/otp/confirm/` | Account security | |
| `customers.customer.request_deletion` | `POST /api/v1/customers/me/delete/` | Account security | Refused while orders are open; shared 10/hour password re-check budget |
| `customers.customer.confirm_deletion` | `POST /api/v1/customers/me/delete/confirm/` | Account security | Anonymizes; obligations re-checked under the customer lock |
| `customers.wishlist_item.list_admin` | `GET /api/v1/customers/admin/<id>/wishlist/` | Admin oversight | Staff |
| `customers.session.refresh` | `POST /api/v1/customers/refresh/` | Register & sign in | PUBLIC; rotation + family revocation (only for a rotated token); cookie + `Origin` in staging/production |
| `customers.session.logout` | `POST /api/v1/customers/logout/` | Register & sign in | Current session only |
| `customers.customer.me` | `GET /api/v1/customers/me/` | Manage identity | |
| `customers.customer.update_me` | `PATCH /api/v1/customers/me/` | Manage identity | Consent changes logged |
| `customers.customer.change_password` | `POST /api/v1/customers/me/password/` | Manage identity | Revokes every session; forgets trusted devices; shared 10/hour password re-check budget |
| `customers.address.list` | `GET /api/v1/customers/me/addresses/` | Manage identity | |
| `customers.address.create` | `POST /api/v1/customers/me/addresses/` | Manage identity | Max 10; first becomes both defaults |
| `customers.address.update` | `PATCH /api/v1/customers/me/addresses/<id>/` | Manage identity | Default flags move atomically |
| `customers.address.delete` | `DELETE /api/v1/customers/me/addresses/<id>/` | Manage identity | Orders keep snapshots |
| `customers.wishlist_item.list` | `GET /api/v1/customers/me/wishlist/` | Wishlist | Embeds inventory ProductCards |
| `customers.wishlist_item.create` | `POST /api/v1/customers/me/wishlist/` | Wishlist | Storefront-visible products only |
| `customers.wishlist_item.delete` | `DELETE /api/v1/customers/me/wishlist/<id>/` | Wishlist | |
| `customers.stock_alert.list` | `GET /api/v1/customers/me/stock-alerts/` | Back in stock | |
| `customers.stock_alert.create` | `POST /api/v1/customers/me/stock-alerts/` | Back in stock | Verified email; out-of-stock variants only |
| `customers.stock_alert.delete` | `DELETE /api/v1/customers/me/stock-alerts/<id>/` | Back in stock | |
| `customers.review.list_own` | `GET /api/v1/customers/me/reviews/` | Review | Status + rejection note |
| `customers.review.create` | `POST /api/v1/customers/me/reviews/` | Review | One per product; enters queue as pending |
| `customers.review.update` | `PATCH /api/v1/customers/me/reviews/<id>/` | Review | Resets to pending |
| `customers.review.delete` | `DELETE /api/v1/customers/me/reviews/<id>/` | Review | Frees the slot |
| `customers.activity_event.track` | `POST /api/v1/customers/me/activity/` | Track & recall activity | `product_viewed`/`product_searched` only; 120/min |
| `customers.activity_event.recently_viewed` | `GET /api/v1/customers/me/recently-viewed/` | Track & recall activity | Max 20 distinct products |
| `customers.review.list_public` | `GET /api/v1/customers/public/reviews/` | Review | PUBLIC; paginated; `meta.rating` star summary + breakdown; sort/filter; verified buyer |
| `customers.customer.list` | `GET /api/v1/customers/admin/` | Admin oversight | Paginated; trigram name search; `blocked` excludes deleted accounts |
| `customers.customer.read` | `GET /api/v1/customers/admin/<id>/` | Admin oversight | Identity + consents + addresses |
| `customers.customer.block` | `POST /api/v1/customers/admin/<id>/block/` | Admin oversight | Revokes all sessions; audited |
| `customers.customer.restore` | `POST /api/v1/customers/admin/<id>/restore/` | Admin oversight | Clears lockout too; audited |
| `customers.activity_event.list` | `GET /api/v1/customers/admin/<id>/activity/` | Admin oversight | Paginated timeline |
| `customers.review.moderation_queue` | `GET /api/v1/customers/admin/reviews/` | Review moderation; Admin oversight | Paginated; oldest first; `?customer=` + `?status=all` for one customer's reviews |
| `customers.review.moderate` | `POST /api/v1/customers/admin/reviews/<id>/moderate/` | Review moderation | Pending only; requires `expected_updated_at`; 409 when edited since read; audited |

## Cross-app dependencies

- **This app references (outbound):** inventory's storefront endpoints supply the products these flows
  act on — product ids/slugs come from `inventory.storefront.detail` and `inventory.storefront.browse`
  **(cross-app: inventory)**, and wishlist/recently-viewed rows embed inventory's ProductCard shape.
  Every email in these flows is queued in the notifications outbox and sent by its worker
  **(cross-app: notifications)**. Staff block/restore/moderation and a customer's account deletion emit central audit events through the audit `record_event`
  service **(cross-app: audit)** — visible in the audit app's log screen, not through a customers
  endpoint.
- **Referenced by other apps (inbound):** `concepts/inventory_flows.md`'s "Shop the catalogue" flow
  gains the review plug-ins on Store / Product detail: the review list + star summary call
  `customers.review.list_public`, and the "write a review" box calls `customers.review.create` /
  `customers.review.update`. The `orders` app's checkout logs `order_placed`
  activity events into this app's timeline (service-level, no endpoint), reads
  `customers.address.list` for the checkout address picker, needs a verified email (and its
  refusal points to `customers.customer.resend_verification`), and vetoes account deletion while
  an order is open (its checkout is to take the customer row lock deletion re-checks under —
  `INTEGRATION.md` §2).

When an endpoint here is added, changed, or deprecated, grep `concepts/*_flows.md` for its
`permission_key` and update every referencing flow in the same commit (the CLAUDE.md §36 ripple rule) —
not just this file.

## Open questions

- Forgot-password, email verification, login codes and deletion shipped 2026-09-26 (ROADMAP.md §17
  Phase 3); see the flows above.
- The admin gate is `is_staff`: every administrator reaches every oversight step. Finer staff roles
  resolve when views enforce permission keys (the `staff` tier itself was removed on 2026-08-18).
- Anonymous (pre-login) activity tracking is drafted out of V1; if it ever lands, the track flow
  gains a guest identity + merge-at-login step.
- Whether checkout (orders app, shipped) links or embeds the address book UI — affects only the
  screens, not these endpoints.
