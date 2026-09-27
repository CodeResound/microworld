# Security — Customers

**Owner app:** `customers`
**Version:** 2.1.0
**Status:** Active
**Created:** 2026-08-18

This document is required per project rulebook §19 (Documentation Requirements) because `customers` makes its own security-relevant decisions beyond the project's standard auth pattern: a second, parallel identity and token system for shoppers, its own lockout/rotation/revocation rules, and a privacy posture for behavioural data.

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial security decisions for the customers rebuild |
| 2.0.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §17 Phase 3: §2 registration no longer reveals taken addresses; §3 `auth_time` and cookie transport; new §6 (login codes and trusted devices), §7 (emailed links, reset, email change, revert), §8 (deletion), §9 (credential events) |
| 2.1.0 | 2026-09-27 | AI (Claude Opus 5.5) | Auth hardening (2026-09-27 audit, owner-approved): §2 an unknown email costs one hash check and locks exactly like a real account, with the accepted trade-off stated; §2 per-customer throttles on the password re-checks; §6 resends capped and counted against the hourly code budget |

---

## §1 Two identity systems, disjoint by construction

Shoppers are not staff. `Customer` is a separate model from `authenticate.User` — different lifecycle (self-signup vs provisioned), different threat profile (internet-facing credential stuffing vs a small known population), different session table (`CustomerSession` vs the staff session), and a deliberately **disjoint token vocabulary**:

- A customer access token carries `token_kind="customer"`, `customer_id`, and `csid` — and none of the staff claims. The staff authenticator requires its own claims and finds none here; `CustomerJWTAuthentication` requires `token_kind="customer"` and rejects staff tokens with `wrong_token_kind`. Neither surface can accept the other's tokens even though both are signed with the project's SimpleJWT key — the rejection is structural, not a lookup that could regress.
- The customer admin-oversight endpoints additionally gate on `is_staff`. `Customer.is_staff` is a **property hardwired to `False`** (`models.py`) — not a database column that a bug or a mass-assignment could flip. A customer principal reaching a staff gate fails closed; `Customer.is_authenticated` is likewise a property (`True`) only so DRF's duck-typing treats an authenticated shopper as a user object.
- Consequence for reviewers: adding any claim shared between the two token kinds, or giving `Customer` a writable staff flag, is an auth behavior change (§28 item 4) — do not.

## §2 Credential handling

- **Hashing:** Django's hasher stack with **Argon2id primary** (`PASSWORD_HASHERS` in settings) — the same stack as staff. The hash never serializes: every customer serializer declares an explicit `fields` list that omits `password`, so a new field cannot leak it by default.
- **Strength:** registration and password change run the full `AUTH_PASSWORD_VALIDATORS` set (min length 12, common/numeric/similarity) — identical to the staff surface. Failures surface as `CUSTOMERS_PASSWORD_WEAK` (400) with the validator messages.
- **Enumeration:** login returns one generic `CUSTOMERS_CREDENTIALS_INVALID` for unknown-email and wrong-password alike. The unknown-email path (`services._fail_unknown_login`) does the same work as a real account: one `check_password` against a hash computed once per process (`_dummy_password_hash`) — until 2026-09-27 it ran `make_password` as well, two Argon2 hashes against one, which made unknown addresses measurably slower. Registration no longer reveals email existence (revision 2026-09-26): it always answers 202 "check your email", hashes the password on both paths so they cost the same, and sends the owner of a taken address a "you already have an account" email instead. The serializer declares `email` explicitly: a `ModelSerializer` would otherwise add the model's uniqueness check and answer "already exists" with a 400, reopening the leak (caught by the tests while building this). Changing email is non-revealing the same way (§7). The public review list does not probe products either: an unknown product id returns an empty page, not a 404.
- **Lockout:** 5 consecutive failures lock the account for 15 minutes (`lockout_until`); the counter resets on success and on lock. During the window even the correct password is refused (`CUSTOMERS_ACCOUNT_LOCKED`, 429 — a throttle-shaped answer, since it is one). Numbers mirror the staff surface. Lockout state is cleared by a successful login after expiry, a password reset, and an admin restore.
- **Unknown emails lock identically (owner decision 2026-09-27: "lock unknown emails too, keep the 429").** Before, only a real account could ever answer `CUSTOMERS_ACCOUNT_LOCKED`, so five wrong passwords proved an address had an account. Now an address with no account is counted in the cache under `salted_hmac` of the normalized address (never the address itself), with atomic `cache.add` slots so parallel guesses cannot undercount (the database cache's `incr` is a read-modify-write), and the 5th consecutive failure locks it for the same 15 minutes. The lock is checked before the password, as for a real account, and the 429 body has the same shape, including `locked_until`. Residual differences: a real account's failures are kept until a success or a lock, an unknown address's for 24 hours each (`UNKNOWN_LOGIN_FAILURE_TTL`) — telling them apart needs failures spread over more than a day; and the cache can evict counters early under heavy load (`CACHE_MAX_ENTRIES`), the same limit the throttles live with.
- **Accepted trade-off:** anyone who knows an address can lock its sign-in for 15 minutes by failing 5 times, and repeat that, bounded only by the per-IP login throttle. That was already true of every real account; it now applies uniformly, which is what makes the lock uninformative. The lock never touches existing sessions, and a password reset clears it.
- **Throttles:** the three public account endpoints carry scoped per-IP rates sized against credential stuffing and signup abuse — `customer_register` 10/hour, `customer_login_ip` 20/minute, `customer_refresh` 60/minute — replacing the anon default on those views. Lockout is per-address, throttling per-IP; together they cover both the one-account/many-passwords and many-accounts/one-IP shapes.
- **Password re-checks after login:** password change, email change and the first step of account deletion each verify the current password. They share `customer_password_check` (10/hour per customer), and email change, which mails two addresses per request, also has `customer_email_change` (5/hour per customer). Before 2026-09-27 they had only the default 1000/hour user rate, so a stolen access token was a password-guessing oracle that the login lockout never saw.

## §3 Session model

The design mirrors the staff surface (`authenticate`'s session-bound JWT): a valid signature alone is never enough.

- **Opaque, rotated refresh:** the refresh credential is 48 random bytes, not a JWT — nothing to decode, nothing to forge offline. Only its **SHA-256** is stored (`refresh_token_hash`); a database read cannot recover a usable token. Every refresh retires the old session row and issues a new one in the same `family_id`.
- **Reuse = compromise:** presenting an already-rotated refresh token is treated as theft evidence, not user error — every active session in the family is revoked (`rotated_reuse`) and the caller gets `CUSTOMERS_REFRESH_REUSED`. Rotation runs under a row lock so two racing refreshes with one token serialize instead of double-issuing.
- **Per-request session check:** `CustomerJWTAuthentication` re-reads the `csid` session on every request and rejects revoked, expired (idle 12h / absolute 7d, reusing the `AUTH_SESSION_*` lifetimes), owner-mismatched, or blocked-account sessions. Logout, block, and family revocation therefore bite within one request, despite 15-minute access tokens.
- **Device ceiling by eviction, not refusal:** at most `CUSTOMER_MAX_ACTIVE_DEVICES` (5) active sessions per customer; a 6th login evicts the least-recently-used session (`device_limit`) instead of refusing — a shopper with a new phone must never be locked out of buying. Re-login on a known `device_id` replaces that device's session (`replaced_same_device`), so devices don't accumulate. Staff, with a stricter posture, are refused; shoppers are evicted — deliberate asymmetry.
- **Password change and block revoke everything:** both call `revoke_all_sessions` (reasons `password_change` / `blocked`). As a backstop, the authenticator and refresh reject any session whose `auth_time` predates `password_changed_at` (`session_stale`). `auth_time` is the login behind the session and is copied through rotation, so a refresh that commits just after a reset — whose revoke pass could not see the new row — still produces a dead session (`docs/DEBUG_HISTORY.md` 2026-09-26).
- **Transport:** staging and production keep the refresh token and the trusted-device secret in `Secure; HttpOnly; SameSite=Lax` cookies scoped to `/api/v1/customers/`, never in a body. `SameSite=Lax` still lets a sibling subdomain send them, so `refresh` and `logout` also require an allow-listed `Origin` header.
- Sessions are never deleted, only revoked with a reason — the session table doubles as the login audit trail (`DATA_CONTRACT.md §2`).

## §4 Ownership scoping

Every self-service query starts from the authenticated customer, not from the id in the URL: `customer.addresses.filter(pk=…)`, `customer.wishlist_items.filter(pk=…)`, `customer.reviews.filter(pk=…)` (`selectors.py`). A record that exists but belongs to someone else is therefore **404, not 403** — the concept's no-existence-probing rule: an attacker iterating UUIDs learns nothing about which ids are live. There is no "shared" or "public" state on this surface to get wrong; the scoping is the query root, so a new endpoint that follows the selector pattern inherits it. The `/me/` profile endpoints take no id at all — the subject is always the token's session owner.

## §5 Privacy of shopper data

- **Public review shape masks the reviewer:** the storefront serializer exposes a display name string only — no customer id, email, or any linkable identifier, and no moderation internals. The moderation verdict trail (`moderated_by`, `moderated_at`) never leaves the staff surface; the author sees only their own `status` and `moderation_note`.
- **The activity log is behavioural data, not telemetry exhaust:** written by customer actions (and the two client beacons), readable by exactly two parties — Admin (full per-customer timeline, `customers.activity_event.list`) and the customer themself, who sees only the recently-viewed slice (distinct products, max 20). There is no cross-customer aggregate endpoint, no anonymous tracking, and no export.
- **Retention:** activity rows are pruned after 12 months by `prune_activity_events` (cron; refuses windows under 30 days) — the one sanctioned delete path for an otherwise append-only log. Behavioural history is a liability with a shelf life, not an asset to hoard.
- **Consent is provable:** `newsletter_opt_in` / `marketing_opt_in` / `preferred_channel` changes append a `consent_changed` event capturing from/to values, and registration logs the initial flags — marketing can prove opt-in (who, what, when) without a separate consent ledger.
- **Blocking is staff-attributed:** block/restore/moderation additionally emit central audit events (actor, reason) via the audit app — shopper-affecting staff power always lands in the tamper-evident log.

## §6 Login codes and trusted devices (revision 2026-09-26)

- A correct password is not enough on a device the customer has not trusted, or on any device when they chose "always ask": a 6-digit code is emailed and the session is issued only after it. The lockout counter and `last_login_at` reset only then, so a password guess never clears the lock.
- A blocked account is refused before any code is sent; a deleted account's email is scrambled, so it reads as unknown.
- Codes are created by the notifications worker when the email is sent and stored only as HMAC-SHA256 under a key derived from `SECRET_KEY` (`salted_hmac`), so a database read alone cannot try all 10^6 values offline. `SECRET_KEY` rotation merely voids codes that live 10 minutes, so no dedicated key is needed (unlike the staff backup codes).
- Limits: 5 tries per code; 10 wrong codes in an hour across all codes set the 15-minute account lockout (counted under a row lock); at most 5 codes sent per hour, new challenges and resends together; a code resent at most 3 times (`MAX_RESENDS_PER_CHALLENGE`). A resend replaces the code and keeps the try count. Until 2026-09-27 resends were limited only by the per-IP `customer_code` throttle, so anyone holding a challenge id — including someone who registered the victim's address and signed in from a new device — could mail that inbox 20 times a minute. Resends are counted in the cache with atomic `add` slots (per challenge for its 10 minutes, per customer for an hour). Checked in constant time under `select_for_update`.
- A login code is bound to the device that asked; a code from another device's challenge is refused.
- Trust = the `device_id` **and** the SHA-256 of a 32-byte secret held in an HttpOnly cookie (90 days). The client-chosen `device_id` alone proves nothing. Customers can list and forget trusted devices; every credential event forgets them all.
- Entering a code proves the inbox, so it verifies the email the code went to.

## §7 Emailed links: verification, reset, email change, revert

- Links are created at send time, stored only as SHA-256, and point at `STOREFRONT_BASE_URL` (never the request's `Host`) with the token in the URL fragment. Opening a link does nothing; a POST does.
- Reset requests go through a `RecoveryRequest`: identical 202 for every address, throttled per IP and per submitted email before any lookup, resolved by the worker. A link goes only to the account's current `email` (never `pending_email`).
- Reset and verify tokens are bound to the password epoch and their target address; a newer one replaces the older; each works once (conditional update).
- A reset that first proves an unverified address also clears that account's addresses and consents: whoever registered the address may not have owned it, and the real owner now does. Accounts never verified or signed in to are purged after 7 days, so an address cannot be squatted.
- Email change needs the current password, holds the address as pending, and never says whether it is taken — the new address gets either a link or a plain "already has an account" notice. A verified old address gets a 7-day "this wasn't me" link.
- "This wasn't me" restores the old address, signs out every device, forgets trusted devices, kills every link and code, and makes the password unusable; the owner recovers with a reset at the restored address. Chosen over a staff block so the rightful owner recovers without contacting the store. Revert links are not epoch-bound, so an attacker's later password reset cannot cancel them.

## §8 Account deletion

- Needs the password and an emailed code. Refused while an order is open or money is owed either way — decided by a guard the orders module registers, so this app never imports orders.
- Deletion anonymizes rather than removes (orders reference the row): identifying fields are scrambled or cleared, personal records (addresses, wishlist, activity, devices, links, codes) deleted, sessions revoked, queued email cancelled, and an audit event written. Orders keep their shipping snapshot for the store's books; reviews stay under "Former customer". The old email and password no longer sign in, and staff cannot block or restore a deleted account.

## §9 Credential events

A password change or reset, a verified email change, a staff block, a revert and a deletion each delete every verify and reset token, every open code challenge and every trusted device, and cancel any such email still queued, so the worker cannot mint a fresh secret after the event. Revert tokens survive them. Notices go only to a verified address, carry fixed subjects with no user-entered text, and contain no link.
