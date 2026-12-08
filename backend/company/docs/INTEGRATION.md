# Integration — Company

**Owner app:** `company`
**Version:** 1.4.0
**Status:** Active
**Created:** 2026-08-18

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial integration contract — 5 endpoints: public profile with hours + open-now, admin profile read/update with image uploads, bulk hours set, public media streaming |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | CompanyAdmin includes `hours`; MediaMap paths are versioned (`?v=`); §7 re-save note clarified (admin-portal requests 5.1–5.3). Additive |
| 1.2.0 | 2026-09-26 | AI (Claude Opus 5.5) | An image field sent as `null` clears it (the contract wrongly said `null` was rejected); a cleared or replaced file is deleted. The public profile carries `Cache-Control: public, max-age=60`. §9 gaps rewritten with the reason each stays open. Additive |
| 1.3.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 1: the public endpoints ignore a sent token instead of refusing it with 401; before the first save the public profile returns the full CompanyPublic shape with defaults (it returned only `hours` and `is_open_now`); the claim that the first public read creates the row is corrected |
| 1.4.0 | 2026-09-27 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 7: CompanyPublic and CompanyAdmin gain `whatsapp_number`, `map_url`, `vat_registered`; `pan_number` is public (owner decision, §18.1) |

---

## 1. Module

- **Name:** Company — the store's own face: one enforced-singleton store profile (identity, contacts, map pin, logos/hero, social links) and the weekly business hours, with "open now" derived server-side in Nepal time. Public read for the storefront's header/footer/about/contact; staff-only writes, audited. It does **not** own other apps' operational settings (no key-value settings table shipped — see §9).
- **Base path:** `/api/v1/company/`
- **Auth:** the two public endpoints (`public/profile/`, `media/<field>/`) need no auth, and a Bearer token sent to them (a shopper's, or an expired one) is ignored, never refused. The `admin/…` endpoints need a Bearer **staff** access token with administrator authority (`is_staff`), issued by the authenticate module.
- **Status:** active

## 2. Requires

| Depends on | Kind | Why | What breaks without it |
|------------|------|-----|------------------------|
| `core` | framework | Response envelope, global exception handler, the `storefront_read` throttle scope, Unicode normalization of user-entered text, and the Nepal timezone constant that derives `is_open_now` in NPT | Responses lose the `{ success, message, data, meta }` shape and the 401/403/404/429 codes; `is_open_now` cannot be derived in Nepal time |
| `authenticate` | framework | Supplies the staff request user for the write gate (`is_authenticated` + `is_staff`) on every `admin/…` endpoint | Every admin endpoint returns 401/403 for everyone; the profile and hours become read-only |
| `inventory` | utility import | Shared upload validation — image uploads are content-validated (Pillow decode, format whitelist, size caps) by the inventory module's `validate_image_upload`; **no model coupling** (recorded in both apps' `DATA_CONTRACT.md`) | Logo/hero uploads cannot be validated or accepted |
| `audit` | service call | Profile updates and hours updates each emit one central audit event through the audit module's `record_event` service (synchronous, inside the write transaction) | Admin writes fail outright; the store profile loses its change accountability trail |

**Consumed by (inbound):** the storefront layout (inventory module's public surface) renders its header/footer branding, hours, and open-now badge from this module's public profile and media endpoints. No other module calls into this one server-side.

## 3. Conventions

- **Response:** project envelope — `{ success: true, message, data, meta }`; `message` is an empty string throughout this module. **Exception:** the media endpoint returns **raw file bytes** with `Cache-Control: public, max-age=86400` — not the JSON envelope. Every path in the `media` map is a **relative** path to it; prefix your API origin.
- **Error:** `{ success: false, error: { code, message, details }, meta }` — `details` carries per-field messages on validation failures.

```json
{ "success": false, "error": { "code": "COMPANY_HOURS_INVALID", "message": "Weekday 2: closes_at must be after opens_at.", "details": {} }, "meta": {} }
```

- **Auth failures** (admin endpoints only): `AUTHENTICATION_REQUIRED` (401) — no token; `AUTHENTICATION_FAILED` (401) — bad/expired token, revoked session, wrong token kind; `PERMISSION_DENIED` (403) — authenticated but not an administrator.
- **Pagination:** not paginated — single objects and a fixed 7-row array only.
- **Caching:** a successful public profile read carries `Cache-Control: public, max-age=60`; the media bytes carry one day (`max-age=86400`, made safe by the versioned paths). Errors and admin responses carry no public cache header.
- **Throttling:** the two public endpoints share the per-IP `storefront_read` scope (120/minute — replaces the anonymous default; same scope as the inventory storefront). Admin endpoints use the project default (1000/hour authenticated). A trip returns `RATE_LIMIT_EXCEEDED` (429) with `Retry-After`.
- **Write statuses:** all writes return **200** (the module has no create — the profile row exists implicitly).
- **IDs:** the public profile exposes **no id** (it is "the" store); the admin profile has a UUID `id`. The media endpoint is addressed by field name, not id.
- **Times:** `updated_at` is ISO 8601 UTC. Hours are wall-clock **Nepal-time** strings `"HH:MM:SS"` (send `"HH:MM"` or `"HH:MM:SS"`); no BS calendar fields exist in this module. `is_open_now` is computed against Nepal time (UTC+5:45) at request time.
- **Decimals:** `latitude`/`longitude` are decimal strings with 6 places (e.g. `"27.704300"`), or `null`.
- **List/search/filter/order params:** none.

## 4. Models

**BusinessHour** — `{ weekday, opens_at?, closes_at?, is_closed }`
- `weekday` 0 (Monday) – 6 (Sunday), one row each; times are null exactly when `is_closed` is true.

**MediaMap** — `{ logo_light?, logo_dark?, hero_image? }`
- Each value is a relative streaming path with a version, e.g. `/api/v1/company/media/logo_light/?v=1787045400000000`, or `null` when that image is unset. The version changes whenever the profile is saved, so a replaced image never comes back stale from the one-day cache. Use the path exactly as given, without stripping `?v=`. `logo_light` is for dark backgrounds, `logo_dark` for light ones.

**CompanyPublic** — `{ name, tagline, description, pan_number, vat_registered, contact_email, support_email, phone_primary, phone_secondary, whatsapp_number, address, latitude?, longitude?, map_url, facebook_url, instagram_url, tiktok_url, traffic_note, media:json, hours:[BusinessHour], is_open_now? }`
- No `id`. `pan_number` and `vat_registered` are for the footer ("PAN 601234567 · VAT registered"). `whatsapp_number` is international form (`+9779801234567`) — the WhatsApp link is `https://wa.me/` plus the digits without `+`; hide the button when it is `""`. `map_url` is the map place page for "Visit store"; fall back to `latitude`/`longitude` when it is `""`. `media` is a MediaMap. `hours` is an empty array until staff first set them; `is_open_now` is `null` when today's row is unset, else `true`/`false` derived in Nepal time.

**CompanyAdmin** — `{ id, name, tagline, description, pan_number, vat_registered, contact_email, support_email, phone_primary, phone_secondary, whatsapp_number, address, latitude?, longitude?, map_url, facebook_url, instagram_url, tiktok_url, traffic_note, media:json, updated_at, hours:[BusinessHour] }`
- The staff view: adds `id` and `updated_at`. The three image fields are **write-only** — uploads never echo back; read them via the `media` map. `hours` is the same weekly list as the public profile, or empty until first set. It is written through the hours endpoint.

**HoursRequest (input only)** — send a **bare JSON array** of exactly 7 BusinessHour rows (`weekday` 0–6 once each; `is_closed` rows may omit/null the times — they are nulled server-side; open rows need both times, close after open).

### Worked examples

`GET /api/v1/company/public/profile/` → 200, **CompanyPublic** (as `data`; `hours` truncated to two rows for brevity — the real array has 7):

```json
{
  "name": "Microworld",
  "tagline": "Tech that works",
  "description": "Kathmandu's computer store since 2010.",
  "pan_number": "601234567",
  "vat_registered": true,
  "contact_email": "hello@microworld.com.np",
  "support_email": "support@microworld.com.np",
  "phone_primary": "01-45XXXXX",
  "phone_secondary": "",
  "whatsapp_number": "+9779801234567",
  "address": "New Road, Kathmandu",
  "latitude": "27.704300",
  "longitude": "85.307200",
  "map_url": "https://maps.app.goo.gl/abc123",
  "facebook_url": "https://facebook.com/microworldnp",
  "instagram_url": "",
  "tiktok_url": "",
  "traffic_note": "Parking behind the building",
  "media": { "logo_light": "/api/v1/company/media/logo_light/?v=1787045400000000", "logo_dark": "/api/v1/company/media/logo_dark/?v=1787045400000000", "hero_image": null },
  "hours": [
    { "weekday": 0, "opens_at": "10:00:00", "closes_at": "19:00:00", "is_closed": false },
    { "weekday": 6, "opens_at": null, "closes_at": null, "is_closed": true }
  ],
  "is_open_now": true
}
```

`GET /api/v1/company/admin/profile/` → 200, **CompanyAdmin** (as `data`):

```json
{
  "id": "f2b7c9d1-3a45-4e8b-9c01-6d2e7f8a9b0c",
  "name": "Microworld",
  "tagline": "Tech that works",
  "description": "Kathmandu's computer store since 2010.",
  "pan_number": "601234567",
  "vat_registered": true,
  "contact_email": "hello@microworld.com.np",
  "support_email": "support@microworld.com.np",
  "phone_primary": "01-45XXXXX",
  "phone_secondary": "",
  "whatsapp_number": "+9779801234567",
  "address": "New Road, Kathmandu",
  "latitude": "27.704300",
  "longitude": "85.307200",
  "map_url": "https://maps.app.goo.gl/abc123",
  "facebook_url": "https://facebook.com/microworldnp",
  "instagram_url": "",
  "tiktok_url": "",
  "traffic_note": "Parking behind the building",
  "media": { "logo_light": "/api/v1/company/media/logo_light/?v=1787045400000000", "logo_dark": "/api/v1/company/media/logo_dark/?v=1787045400000000", "hero_image": null },
  "updated_at": "2026-08-18T09:30:00Z",
  "hours": [
    { "weekday": 0, "opens_at": "10:00:00", "closes_at": "19:00:00", "is_closed": false },
    { "weekday": 6, "opens_at": null, "closes_at": null, "is_closed": true }
  ]
}
```

## 5. Enums

- none — this module has no choice fields. `BusinessHour.weekday` is a plain integer: `0` = Monday … `6` = Sunday (Python convention, not ISO's 1–7).

## 6. Dependency order

- The profile row needs nothing — it exists implicitly (created server-side on first touch; there is no create endpoint and can never be a second row)
- `hours` / a non-null `is_open_now` need staff to have set the weekly hours once
- A non-null `media` path needs staff to have uploaded that image
- Admin writes need a staff token `(authenticate module)`

**Start here:** read-only public consumer — `GET /api/v1/company/public/profile/` (works from the first request, with empty/default values). Staff — `GET /api/v1/company/admin/profile/`, then PATCH.

## 7. Endpoints

### Store profile (public) — `/api/v1/company/public/profile/`

**Use it when:** the storefront header/footer (name, logos, open-now badge), the about page, and the contact page (map pin, phones, socials, hours table).
**Methods:**
- `GET /api/v1/company/public/profile/` — the whole public face in one call (permission: `company.profile.read_public`, risk: low)
**Send (create/update):** none.
**Returns:** CompanyPublic.
**Requires state:** none — no auth. The full CompanyPublic shape is returned from the very first request: until staff first save the profile, `name` is `"Microworld"`, every other text field is `""`, `latitude`/`longitude` and every `media` path are `null`, `hours` is `[]` and `is_open_now` is `null`.
**Side effects:** none — a public read never creates or changes the profile.
**Notes:**
- `is_open_now` is server-derived in Nepal time at the moment of the request — render it as-is, do not recompute client-side; `null` means "hours not set", not "closed".
- One call serves the whole layout — there is no separate hours endpoint on the public surface.
**Errors:**
- none (only `RATE_LIMIT_EXCEEDED` 429 on the shared per-IP scope).

### Media files — `/api/v1/company/media/<field>/` — **PUBLIC**

**Use it when:** rendering any image the `media` map referenced — logos in the header/footer, the hero on the storefront.
**Methods:**
- `GET /api/v1/company/media/<field>/` — raw image bytes for `logo_light` | `logo_dark` | `hero_image` (permission: `company.profile.media`, risk: low)
**Send (create/update):** none.
**Returns:** raw file bytes with `Cache-Control: public, max-age=86400` — not the JSON envelope.
**Requires state:** that image has been uploaded by staff (the `media` map already shows `null` for unset fields — don't request those).
**Side effects:** none.
**Notes:**
- `<field>` is whitelisted to the three names above — nothing else is ever streamable.
**Errors:**
- `NOT_FOUND` (404) — unknown field name, or a whitelisted field with no image set.

### Store profile (admin) — `/api/v1/company/admin/profile/`

**Use it when:** the admin store-settings screen — the profile form with logo/hero upload slots.
**Methods:**
- `GET /api/v1/company/admin/profile/` — the full profile incl. PAN (permission: `company.profile.read`, risk: low)
- `PATCH /api/v1/company/admin/profile/` — partial update incl. image uploads (permission: `company.profile.update`, risk: medium)
**Send (create/update):**
- update: any subset of `name`, `tagline`, `description`, `pan_number`, `vat_registered`, `contact_email`, `support_email`, `phone_primary`, `phone_secondary`, `whatsapp_number` (`+` then 8–15 digits; spaces and dashes dropped), `address`, `latitude`, `longitude`, `map_url` (https), `facebook_url`, `instagram_url`, `tiktok_url`, `traffic_note` (JSON), and/or `logo_light`, `logo_dark`, `hero_image` as `multipart/form-data` file parts — JPEG/PNG/WEBP, content-validated by decoding; logos ≤ 2 MB, hero ≤ 5 MB
**Returns:** CompanyAdmin (both; the PATCH response carries the refreshed, re-versioned `media` paths, and `hours`).
**Requires state:** an administrator (`is_staff`) token.
**Side effects:** PATCH emits one central audit event `(audit module)`. Changes are live on the public profile immediately; a public reader may see the previous profile for up to a minute (its cache lifetime). A cleared or replaced image file is deleted from storage. GET: none.
**Notes:**
- Clear an image by sending that field as `null` in a JSON body (for example `{ "hero_image": null }`); its `media` path becomes `null`. Replace it with a new multipart file part.
- Text fields are Unicode-normalized server-side; don't rely on byte-identical round-trips of accented input.
**Errors:**
- `VALIDATION_ERROR` (400) — image oversize / not a decodable image / format outside JPEG/PNG/WEBP, or malformed email/URL/decimal; per-field messages in `error.details`.

### Business hours (admin) — `/api/v1/company/admin/hours/`

**Use it when:** the admin store-settings hours grid — seven rows, edited and saved as one unit.
**Methods:**
- `PUT /api/v1/company/admin/hours/` — replace the whole week (permission: `company.business_hour.set`, risk: medium)
**Send (create/update):**
- set: HoursRequest — a bare array of exactly 7 rows, one per `weekday` 0–6
**Returns:** list[BusinessHour] (the 7 stored rows, weekday-ordered).
**Requires state:** an administrator token.
**Side effects:** all previous hour rows are replaced wholesale; one central audit event `(audit module)`; the public profile's `hours` and `is_open_now` reflect the new week immediately.
**Notes:**
- There is no per-day update — always send the full week.
- Closed rows may send their times as `null` (or any value — they are nulled server-side).
- Re-submitting is fully supported — the whole week is replaced each time.
**Errors:**
- `COMPANY_HOURS_INVALID` (400) — weekdays are not exactly 0–6 once each, an open row is missing a time, or close is not after open; the message names the weekday.
- `VALIDATION_ERROR` (400) — malformed row or time value.

## 8. Flows

**Render the storefront layout (visitor)**
1. `GET /api/v1/company/public/profile/` → one CompanyPublic for the whole page shell: name/tagline in the header, contacts + socials + hours table in the footer, `is_open_now` as the open badge (`null` → hide the badge).
2. For each non-null path in `media`: `GET /api/v1/company/media/<field>/` → cached image bytes (pick `logo_light` vs `logo_dark` by the page theme).
   - Failure `NOT_FOUND` on a race (image replaced/reset between the two calls) → fall back to the text name.

**Set up the store's face (staff, first run)**
1. `GET /api/v1/company/admin/profile/` → the defaults (`name: "Microworld"`, empty fields).
2. `PATCH /api/v1/company/admin/profile/` with the filled form + logo/hero multipart parts → 200 CompanyAdmin; audit event recorded `(audit module)`.
   - Failure `VALIDATION_ERROR` on an image → show the per-field message next to the upload slot (size cap or format).
3. `PUT /api/v1/company/admin/hours/` with the 7-row grid → 200; the public profile now serves `hours` and a non-null `is_open_now`.
   - Failure `COMPANY_HOURS_INVALID` → highlight the named weekday's row.

## 9. Gaps

- **No multi-branch.** Exactly one store profile exists; a second branch would be a schema change with its own approval gate.
- **No contact-form inbox.** The contact page is display-only — no message-submission endpoint. The owner declined one on 2026-09-26 (ROADMAP.md §17.1): the store is reached by phone and social channels.
- **`is_open_now` is server-time derived only** — weekly schedule vs. the current Nepal time; there is no holiday/exception calendar, so a festival closure reads "open". The owner declined holiday closures on 2026-09-26 (ROADMAP.md §17.1).
- **No StoreSetting key-value table.** Deliberately not built (minimalism): the one candidate knob — the orders delivery fee — stayed a per-order staff-entered amount in the orders module, so nothing needed it.
- **Admin vs. superadmin is not distinguished here.** Both tiers carry `is_staff`, so either can write the profile and read the PAN. Finer per-key enforcement is an authorization change (`CLAUDE.md` §28 item 5) that needs its own approved session.
- **The media 404 is the generic `NOT_FOUND`** — this app declares no per-resource not-found code; match on the generic one.
