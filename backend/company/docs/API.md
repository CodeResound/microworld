# API Documentation — Company

**Owner app:** `company`
**Version:** 1.4.4
**Status:** Active
**Created:** 2026-08-18
**Base prefix:** `/api/v1/company/`
**Auth:** Two surfaces. (1) **Public storefront** (`public/profile/`, `media/<field>/`): no auth (`AllowAny` with no authentication class, so a sent Bearer token is ignored, never refused), explicitly public — this is the fix for the legacy version's biggest defect (a JWT was required to read the one thing the public site needed, `DATA_CONTRACT.md` Deliberate Deviations). (2) **Admin** (`admin/…`): Bearer staff access token AND `is_staff` — interim access pattern (`CLAUDE.md` §9).
**Throttle:** Public endpoints use the scoped per-IP `storefront_read` throttle (120/minute — same scope as the inventory storefront; the scoped throttle **replaces** the 100/hour anonymous default). Admin endpoints use the project default (`UserRateThrottle` 1000/hour).
**Access level:** Mixed — public read surface, staff-only write surface.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial API docs for the company rebuild — 5 endpoints: public profile with hours + `is_open_now`, admin profile read/update with image uploads, bulk hours set, public media streaming |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | §1.2/§1.3: the admin profile response includes `hours`. Media paths carry `?v=<version>` so replaced images are never served stale from the day-long cache (admin-portal requests 5.2, 5.3) |
| 1.2.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §17 Phase 7: §1.3 an image field sent as `null` clears it, and a cleared or replaced file is deleted after commit (the doc wrongly said `null` was rejected; clearing already worked but left the file); §1.1 successful public reads carry `Cache-Control: public, max-age=60` |
| 1.3.0 | 2026-09-26 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 1 (storefront 0.1, 0.5): the public routes run no authentication, so a sent token is ignored instead of refused with 401; before the first save the public profile returns every field with its default instead of only `hours` and `is_open_now` |
| 1.4.1 | 2026-09-27 | AI (Claude Opus 5.5) | Fix, no contract change: the singleton is a database constraint (migration `0003`), so concurrent first reads of the admin profile create one row; §1.3 locks the row and writes only the sent fields; §2.1 locks it too, so two concurrent PUTs no longer end in a 500. The stale note that public GETs could create the row is corrected |
| 1.4.0 | 2026-09-27 | AI (Claude Opus 5.5) | ROADMAP.md §18 Phase 7 (storefront 7.1, 7.3, 7.4): the profile gains `whatsapp_number`, `map_url`, `vat_registered`; `pan_number` and `vat_registered` are public |
| 1.4.2 | 2026-12-08 | AI (Claude Opus 5.5) | §1.2 uploads are stored without metadata under a generated name (`DEBUG_HISTORY.md` 2026-12-08); the staff gate is the `IsStaff` permission class. No contract change |
| 1.4.3 | 2026-12-08 | AI (Claude Opus 5.5) | Image validation is `core.media.validate_image_upload` (moved from inventory, ROADMAP.md §11.1). No contract change |
| 1.4.4 | 2026-12-11 | AI (Claude Opus 5.5) | No HTTP contract change. Public profile: "open now" is derived from the hours already loaded (one hours query, not two) |

---

## Generic envelopes (referenced throughout)

**Success:**
```json
{ "success": true, "message": "...", "data": { ... }, "meta": {} }
```

**Error:**
```json
{ "success": false, "error": { "code": "ERROR_CODE", "message": "...", "details": {} }, "meta": {} }
```

Nothing here paginates — every JSON response is a single object or a small fixed array (7 hours rows). The media endpoint (§3.1) returns **raw file bytes**, not the envelope.

**AI debugging notes (app-wide):**
- **Singleton semantics.** There is no create, list, or delete endpoint for the profile. The database allows one row (`uniq_company_singleton` on `singleton_key`, `DATA_CONTRACT.md §1`). `services.get_or_create_company()` is the only writer's accessor and lazily creates the row (`name: "Microworld"`) on the first admin touch, with `get_or_create`, so two concurrent first calls end with one row. The public GETs read through `selectors.get_company()` and never write (§1.1 serves an unsaved default before the first save).
- Business logic lives in `services.py`; the only domain error type is `CompanyError` (`company/exceptions.py`), mapped to the error envelope with HTTP 400 in `BusinessHoursAdminView.put`. Serializer failures surface as the generic `VALIDATION_ERROR` (400) with per-field messages in `error.details`.
- Admin-surface auth failures: `AUTHENTICATION_REQUIRED` (401 — no token), `AUTHENTICATION_FAILED` (401 — bad/expired token, revoked session, wrong token kind), `PERMISSION_DENIED` (403 — authenticated but not `is_staff`).
- User-entered text (`name`, `tagline`, `description`, `address`, `traffic_note`) is Unicode-normalized (§39.2) in `CompanyAdminSerializer.validate()`. `services.update_company` mirrors the same normalization, so a direct service caller cannot bypass it (§39.2).
- **Hours are re-settable (design note).** The bulk PUT deserializes through `BusinessHourWriteSerializer`, a plain `Serializer` rather than a `ModelSerializer`, precisely because `BusinessHour.weekday` is `unique=True`: a ModelSerializer's automatic `UniqueValidator` would run *before* the service clears the old rows and make the weekly hours writable exactly once. Row rules (full week, time ordering) belong to `services.set_business_hours`. Guarded by `test_hours_can_be_reset`.
- Media misses (unknown or unset `<field>`) surface as the core generic `NOT_FOUND` (see §3.1); the app declares no per-resource not-found code.

---

## 1. Store Profile

### 1.1 Public profile — `GET /api/v1/company/public/profile/`

**Policy key(s):** `company.profile.read_public` (risk: low)
**Access:** public (documented per §9 — no auth). Throttle: `storefront_read` (120/minute per IP). A 200 carries `Cache-Control: public, max-age=60` (`core.responses.PublicCacheMixin`), so `is_open_now` may lag the clock by up to a minute in a cache.
**Response:** `data` = the public profile: every `DATA_CONTRACT.md §1` field **except** `id`, `created_at`/`updated_at`, and the raw image fields — `pan_number` and `vat_registered` included since 2026-09-26 (owner decision, ROADMAP.md §18.1; they are shown on Nepali storefront footers), and `whatsapp_number` and `map_url` — plus three assembled extras:
- `media` — `{ "logo_light": <path|null>, "logo_dark": <path|null>, "hero_image": <path|null> }`, each a **relative** streaming path (`/api/v1/company/media/<field>/?v=<version>`) when set, `null` when unset. `v` is the company row's `updated_at` in microseconds (`core.media.versioned_media_url`), so a replaced image gets a new URL and the day-long cache is never stale. The stream ignores the query string.
- `hours` — the 7 `BusinessHour` rows (`DATA_CONTRACT.md §2` shape), ordered by `weekday` (0=Monday); an **empty array** until hours are first set.
- `is_open_now` — `true`/`false` derived at request time, **`null`** when today's hours row is unset.
**Before the first save:** the view never creates the row (a public GET must not write), so until staff first save the profile it serializes an unsaved default instance: the full shape above with `name: "Microworld"` (`DEFAULT_COMPANY_NAME`, the name the row is created with), every other text field `""`, `latitude`/`longitude` null, every `media` path null, `hours: []`, `is_open_now: null`. Before 2026-09-26 it returned only `hours` and `is_open_now` (`DEBUG_HISTORY.md`).
**Error codes:** none beyond `RATE_LIMIT_EXCEEDED` (429).
**Business rules:** `is_open_now` is computed in **NPT** (`Asia/Kathmandu`, §39.5): stored-UTC now → localize → Python `weekday()` (0=Monday, matching the model) → today's row; `false` when the row is `is_closed` or has null times, else `opens_at <= now.time() < closes_at` (open-inclusive, close-exclusive). It is never stored.
**Query access pattern:** `selectors.get_business_hours` (all 7 rows, `Meta.ordering` by weekday), and `selectors.is_open_now` picks today's row from those same rows (no second query). No N+1 possible — the tables are 1 and 7 rows.

### 1.2 Admin read — `GET /api/v1/company/admin/profile/`

**Policy key(s):** `company.profile.read` (risk: low)
**Access:** staff.
**Response:** `data` = the admin profile: `id` (UUID), every public text/contact/location/social field, `pan_number`, `vat_registered`, `whatsapp_number`, `map_url`, `media` (same versioned path map as §1.1), `updated_at`, and **`hours`**: the 7 `BusinessHour` rows, or an empty array until they are first set, so the settings screen needs no read of the IP-throttled public profile. The raw image fields are `write_only` and never appear in any response. There is no `is_open_now` here. Hours are written through §2.1.
**Error codes:** none beyond the auth codes.

### 1.3 Admin update — `PATCH /api/v1/company/admin/profile/`

**Policy key(s):** `company.profile.update` (risk: medium)
**Request:** partial — any writable subset of the §1.2 fields. Text/JSON fields as `application/json`; image uploads (`logo_light`, `logo_dark`, `hero_image`) as `multipart/form-data` file parts.
**Response:** `data` = the updated admin profile (§1.2 shape — uploaded images appear only as their `media` paths).
**Validation rules:** text fields normalized (§39.2); emails/URLs by field type; `whatsapp_number` empty or `+` then 8–15 digits with no leading zero (spaces and dashes dropped first, e.g. `+977 980-1234567` → `+9779801234567`); `map_url` empty or an `https://` URL; `latitude`/`longitude` decimal (9,6); each sent image content-validated by `core.media.validate_image_upload` — decoded with **Pillow** (never trusted by extension), format must be JPEG/PNG/WEBP, `logo_light`/`logo_dark` ≤ **2 MB** (`LOGO_MAX_BYTES`), `hero_image` ≤ **5 MB** (`IMAGE_MAX_BYTES`).
**Error codes:** `VALIDATION_ERROR` (400 — oversize/undecodable/unsupported image, bad email/URL/decimal, a local or malformed `whatsapp_number`, a non-https `map_url`; per-field messages in `error.details`); auth codes.
**Business rules:** runs in one transaction via `services.update_company`, which locks the profile row first and saves only the fields sent (`update_fields`), so two admins saving different fields at once both keep their change; emits one central audit event (`company_updated`, actor recorded) through the audit app's `record_event`. An image field sent as `null` (JSON body) **clears** that image; its `media` path becomes `null`. A cleared or replaced file is deleted from storage in `transaction.on_commit`, so a rolled-back update keeps both the reference and the file.

**File uploads (§14 block — applies to `logo_light`, `logo_dark`, `hero_image`):**
- **Allowed file types:** JPEG, PNG, WEBP — by decoded format (`IMAGE_ALLOWED_FORMATS`), never by filename extension.
- **Max size:** `logo_light`/`logo_dark` 2 MB; `hero_image` 5 MB.
- **Storage location:** local filesystem media storage (`upload_to="company/"`) — local-first (§37), same serving decision as inventory images (public data).
- **Filename rule:** `<uuid4 hex>.<extension of the detected format>`, generated by the server (`core.media.sanitized_image_upload`).
- **Original filename handling:** discarded; the client's name and extension never reach storage.
- **Metadata:** the image is re-encoded in its own format without EXIF (GPS position, camera serial, time taken), XMP, comments or PNG text; the ICC profile is kept and the EXIF orientation applied to the pixels. Not resized.
- **MIME validation:** content validation by Pillow decode (`validate_image_upload`); the client-sent content type is ignored.
- **Checksum:** none.
- **Ownership:** the singleton `Company` row (no per-file owner).
- **Access control:** upload staff-only (this endpoint); serving public (§3.1).
- **Deletion rule:** `null` on the field clears it; the cleared or replaced file is deleted after commit (`services.update_company`). An unrelated edit never touches the files.

---

## 2. Business Hours

### 2.1 Set hours — `PUT /api/v1/company/admin/hours/`

**Policy key(s):** `company.business_hour.set` (risk: medium)
**Request:** a **bare JSON array** of exactly 7 rows — `[ { "weekday": 0, "opens_at": "10:00", "closes_at": "19:00", "is_closed": false }, … ]`. `weekday` required; `opens_at`/`closes_at` nullable time strings; `is_closed` defaults `false`.
**Response:** `data` = the 7 stored rows (`DATA_CONTRACT.md §2` shape), weekday-ordered.
**Validation rules (service, in order):** the 7 weekdays must be exactly `0–6` (0=Monday), each once; on a closed row the times are **coerced to null** server-side; on an open row both times are required and `closes_at` must be strictly after `opens_at` (no overnight spans).
**Error codes:** `COMPANY_HOURS_INVALID` (400 — wrong weekday set, missing time on an open row, or `closes_at <= opens_at`; the message names the offending weekday); `VALIDATION_ERROR` (400 — malformed row or time value); auth codes.
**Business rules:** wholesale replacement in one transaction — lock the profile row, delete all rows, bulk-create the 7 sent rows; no per-day PATCH exists. The lock makes concurrent replacements run one after the other (the last one wins); without it the second collided with the first's new rows on the unique weekday and failed with a 500. Emits one audit event (`hours_updated`). The new rows take effect on the public profile's `hours` and `is_open_now` immediately.

---

## 3. Media

### 3.1 Stream media file — `GET /api/v1/company/media/<field>/`

**Policy key(s):** `company.profile.media` (risk: low)
**Access:** public. Throttle: `storefront_read` (120/minute per IP).
**Request:** `<field>` is one of the whitelist `logo_light` | `logo_dark` | `hero_image` (`constants.MEDIA_FIELDS`) — exactly the paths the `media` map in §1.1/§1.2 hands out.
**Response:** **raw file bytes** (`FileResponse`, content type inferred from the file) with `Cache-Control: public, max-age=86400` (1 day) — not the JSON envelope.
**Error codes:** `NOT_FOUND` (404 — `<field>` outside the whitelist, or whitelisted but unset).
**Business rules:** never streams anything outside the three whitelisted fields — no path traversal surface. Clients should render from the `media` map, which is already `null` for unset fields.

---

## Error code reference

All `COMPANY_*` codes are defined in `company/constants.py` (`ErrorCode`). Generic codes come from `core/constants.py` via serializer validation and the global exception handler.

| Code | HTTP | Notes |
|---|---|---|
| `COMPANY_HOURS_INVALID` | 400 | Hours set with a wrong weekday set (not exactly 0–6 once each), a missing time on an open day, or `closes_at <= opens_at` |
| `VALIDATION_ERROR` | 400 | Serializer failure — bad image (oversize/undecodable/unsupported format), malformed time/email/URL/decimal; per-field messages in `error.details` |
| `AUTHENTICATION_REQUIRED` | 401 | No token on an admin endpoint |
| `AUTHENTICATION_FAILED` | 401 | Bad/expired token, revoked session, wrong token kind |
| `PERMISSION_DENIED` | 403 | Authenticated but not `is_staff` on an admin endpoint |
| `NOT_FOUND` | 404 | Media field outside the whitelist, or whitelisted but unset |
| `RATE_LIMIT_EXCEEDED` | 429 | `storefront_read` (public, 120/minute/IP) or project default (staff) tripped; carries `Retry-After` |
