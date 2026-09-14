# Session 20260818_1725 — company, core, orders

Branch `build_company_close_20260818_1653` (chain tip, §34 exception). The final commerce app (`company`) built; the §19.5 consumer review of the orders contract folded in (one machine gap and one unreadable field fixed in code); project docs brought to their completed-inventory state.

## Company

## 1. Module
- Name: company (new this session)
- Base path: `/api/v1/company/`
- Auth: `public/profile/` and `media/<field>/` PUBLIC (`storefront_read` throttle); `admin/…` Bearer + `is_staff`

## 2. Conventions
- Project standard. Singleton semantics: no create/list/delete endpoints exist; the row is created lazily by the first staff write (public reads never create it).
- Domain error: `COMPANY_HOURS_INVALID` (400). Media streams return raw bytes, `Cache-Control: public, max-age=86400`.

## 3. Models
- **CompanyPublic** — `{ name, tagline, description, contact_email, support_email, phone_primary, phone_secondary, address, latitude?, longitude?, facebook_url, instagram_url, tiktok_url, traffic_note, media:json }`; the public profile response adds `hours:[BusinessHour]` and `is_open_now?` (derived in NPT; null when hours unset). No `pan_number` publicly.
- **CompanyAdmin** — CompanyPublic fields plus `{ id, pan_number, updated_at }`; image fields write-only (multipart), read back through `media`.
- **BusinessHour** — `{ weekday, opens_at?, closes_at?, is_closed }` (weekday 0=Monday … 6=Sunday).
- `media` — `{ logo_light?, logo_dark?, hero_image? }`, each a streaming-endpoint path or null.

## 4. Enums
- None (weekday is an integer 0–6).

## 5. Dependency order
- Nothing to create first — the profile exists on first read. **Start here:** `GET /api/v1/company/public/profile/`.

## 6. Endpoints
All 5 endpoints are new; full contract in `company/docs/INTEGRATION.md` §7.

### Store profile — `/api/v1/company/…`
**Use it when:** the storefront header/footer/about/contact; the admin store-settings screen.
**Methods:**
- `GET public/profile/` (PUBLIC — profile + hours + `is_open_now`)
- `GET admin/profile/` and `PATCH admin/profile/` (staff; multipart logo/hero uploads, Pillow-validated: logos ≤ 2 MB, hero ≤ 5 MB)
- `PUT admin/hours/` (staff; exactly 7 rows, one per weekday; `closes_at > opens_at` unless `is_closed`)
- `GET media/<field>/` (PUBLIC — streams `logo_light` / `logo_dark` / `hero_image`; unknown or unset fields 404)
**Returns:** CompanyPublic (+hours/is_open_now) | CompanyAdmin | list[BusinessHour] | image bytes
**Notes:**
- every admin write emits a central audit event
**Errors:**
- `COMPANY_HOURS_INVALID` (400)

## 7. Flows
- **Visitor reads:** storefront loads `public/profile/` once for header/footer/about; renders hours with "open now" from `is_open_now`; media by the paths in `media`.
- **Admin edits:** profile form → `PATCH admin/profile/`; hours grid (7 rows) → `PUT admin/hours/`.

## 8. Gaps
- No multi-branch, no holiday calendar behind `is_open_now`, no contact-form inbox; the `StoreSetting` key-value idea from the concept deliberately not built (minimalism — orders' delivery fee stayed per-order).
- Images can be replaced but not cleared through the API, and a replaced file is left in storage (no orphan cleanup).
- Under the interim §9 gate any `is_staff` account may write the profile and read `pan_number`; the concept's Staff-read-only/Admin-write split awaits the per-app authority design.

**Defects caught by the documentation review and fixed in the same commit:** the weekly hours were effectively **write-once** (a `ModelSerializer`'s automatic `UniqueValidator` on `weekday` ran before the service cleared the old rows — every later save 400'd; now a plain write serializer, guarded by `test_hours_can_be_reset`); the unauthenticated profile/media GETs could **create** the singleton row (a write on a read path — now a read-only selector); `services.update_company` lacked the §39.2 normalization mirror; and a declared-but-never-raised error code was dropped.

## Core

## 1. Module
- Name: core — no endpoint changes this session

## 2. Conventions
- `core/docs/INTEGRATION.md` 1.6.0: `company` added; the "Planned" block retired — **the app inventory is complete**; the stale "future orders" sentence in the inventory dependency edge corrected (§19.5 orders review finding).

## 3.–5.
- No changes.

## 6. Endpoints
- No core endpoint changes. Registry artifacts regenerated (125 → 130 registered endpoints).

## 7.–8.
- No changes beyond §2.

## Orders

## 1. Module
- Name: orders — contract + machine refinements from the §19.5 consumer review

## 2. Conventions
- `details` payloads declared field→list-of-strings throughout; `payments` ordered oldest-first; staff `actor_label` is the username; `actor_type: system` reserved (no producer yet).

## 3. Models
- **OrderDetail**/**OrderAdminDetail** gain `closed_at?` + `closed_at_bs?:json` — the field was written on cancel/return but readable nowhere (§19.5 finding #4).

## 4. Enums
- No value changes.

## 5. Dependency order
- Unchanged.

## 6. Endpoints
- No routes added or removed. **The status machine gains one edge:** `return_requested → delivered` (staff-only) — a return request can now be rejected, re-entering `delivered` without re-stamping `delivered_at` and without stock movement. Previously `return_requested` had exactly one exit, so a frivolous request could never be declined (§19.5 finding #16). Additive, non-breaking (§22).

## 7. Flows
- The return flow gains its rejection branch: staff inspect → `returned` (refund follows) or back to `delivered` with a customer-visible note.

## 8. Gaps
- Still open (documented): no exit from `shipped` besides `delivered` (lost shipments), no return window limit, no fetch-by-order-number, no `?fiscal_year=` on order lists, checkout idempotency relies on the cart emptying (double-click → `ORDERS_CART_EMPTY`).
