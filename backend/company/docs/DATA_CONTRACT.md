# Data Contract — Company

**Owner app:** `company`
**Version:** 1.3.1
**Status:** Active
**Created:** 2026-08-18
**Purpose:** Owns the store's own face: the enforced-singleton store profile (`Company`) and weekly business hours (`BusinessHour`). Public read for the storefront (about/contact/footer, "open now" derived in NPT); Admin write, audited. It does NOT own operational settings of other apps (the orders delivery fee stayed staff-entered per order) or any catalogue/customer data.

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Initial contract for the company rebuild (concepts/company.txt) |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | §1: a cleared (`null`) or replaced image file is deleted from storage after commit. No schema change |
| 1.3.0 | 2026-09-27 | AI (Claude Opus 5.5) | §1 `singleton_key` with `uniq_company_singleton` + `chk_company_singleton_key` (migration `0003_company_singleton_constraint`): the database, not only the service, allows one row. Writes lock the row. `DEBUG_HISTORY.md` 2026-09-27 |
| 1.2.0 | 2026-09-27 | AI (Claude Opus 5.5) | §1 `whatsapp_number`, `map_url`, `vat_registered` (migration `0002_storefront_contact_fields`); `pan_number` is public. ROADMAP.md §18 Phase 7 |
| 1.3.1 | 2026-12-08 | AI (Claude Opus 5.5) | Cross-app dependency on inventory removed: image validation and metadata stripping come from `core.media` |

---

## Deliberate Deviations

- Legacy `Company` was a singleton by convention only (N rows possible) with four **required** ImageFields and free-text `start_date`/`BusinessTime` strings; the rebuild enforces the singleton in the database (`uniq_company_singleton`, since 2026-09-27) and in code (get-or-create service, no create/list/delete endpoint), makes images optional, and uses real `TimeField`s with a unique weekday.
- Legacy required a JWT to read the profile — the one thing the public site needed; the rebuild's read surface is public.

---

## 1. Company

**Purpose:** The one store profile row.
**Table:** `company_company`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| singleton_key | PositiveSmallIntegerField, default 1, unique | — | No | Yes | Always `1` (`COMPANY_SINGLETON_KEY`); its unique constraint is what makes a second row impossible. Never serialized, not editable |
| name | CharField(150) | Yes | No | No | Store name (normalized, §39.2) |
| tagline | CharField(200), blank | No | No | No | |
| description | TextField, blank | No | No | No | About-page copy (plain text) |
| pan_number | CharField(20), blank | No | No | No | PAN/registration; ASCII. Public since 2026-09-26 (owner decision, ROADMAP.md §18.1) |
| vat_registered | BooleanField, default False | No | No | No | Whether the store is VAT-registered; public |
| contact_email | EmailField, blank | No | No | No | |
| support_email | EmailField, blank | No | No | No | |
| phone_primary | CharField(20), blank | No | No | No | |
| phone_secondary | CharField(20), blank | No | No | No | |
| whatsapp_number | CharField(16), blank | No | No | No | International (E.164) form, `+` then 8–15 digits, e.g. `+9779801234567`; spaces and dashes are dropped on write. For the storefront's WhatsApp button |
| address | CharField(255), blank | No | No | No | |
| latitude / longitude | DecimalField(9,6) | No | Yes | No | Map pin |
| map_url | URLField(500), blank | No | No | No | `https://` link to the store's map place page (reviews, photos, directions) |
| logo_light | ImageField | No | Yes | No | For dark backgrounds; ≤ 2 MB, Pillow-validated |
| logo_dark | ImageField | No | Yes | No | For light backgrounds |
| hero_image | ImageField | No | Yes | No | Storefront hero; ≤ 5 MB |
| facebook_url / instagram_url / tiktok_url | URLField, blank | No | No | No | Social links |
| traffic_note | CharField(255), blank | No | No | No | "Parking behind the building" etc. |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** singleton enforced by the database — `uniq_company_singleton` (UNIQUE `singleton_key`) and `chk_company_singleton_key` (`singleton_key = 1`) — and by `services.get_or_create_company()`, which creates the row with `get_or_create` so two concurrent first calls end with one row; no create endpoint exists. `update_company` and `set_business_hours` lock the row (`SELECT … FOR UPDATE`) first; `update_company` saves only the sent fields (`update_fields`); images content-validated (JPEG/PNG/WEBP) by `core.media.validate_image_upload` (a shared utility, §2); text normalized. An image field set to `null` clears it; the file a clear or replacement leaves behind is deleted by `services.update_company` in `transaction.on_commit`.

**Constraints:** `uniq_company_singleton`, `chk_company_singleton_key` (above).

**Migration & rollback (0003):** adds `singleton_key` (every existing row gets 1), then, if more than one row exists, deletes only duplicates holding no data of their own (the default name, every other field empty) — keeping the row that holds data, or the oldest when none does — and **stops without deleting anything** when two or more rows hold data (merge by hand, then re-run). Then the two constraints. Reversing drops the constraints and the column; removed empty duplicates are not restored.

**Soft Delete:** N/A — the row is permanent; fields are emptied, never the row removed.

**Example:**
```json
{ "id": "…", "name": "Microworld", "tagline": "Tech that works", "phone_primary": "01-45XXXXX", "address": "New Road, Kathmandu", "latitude": "27.704300", "longitude": "85.307200" }
```

**Cross-App Dependencies:** none. Image uploads are validated and stripped of metadata by `core.media` (`validate_image_upload`, `sanitized_image_upload`; shared utility, §2).

---

## 2. BusinessHour

**Purpose:** One row per weekday with real times; "open now" is derived in NPT (§39.5) at read, never stored.
**Table:** `company_businesshour`

| Field | Type | Required | Nullable | Generated | Description |
|-------|------|----------|----------|-----------|--------------|
| id | UUID | — | No | Yes | Primary key |
| weekday | PositiveSmallIntegerField, unique | Yes | No | No | 0=Monday … 6=Sunday |
| opens_at | TimeField | No | Yes | No | Null when closed all day |
| closes_at | TimeField | No | Yes | No | |
| is_closed | BooleanField, default False | No | No | No | Closed all day |
| created_at / updated_at | DateTimeField | — | No | Yes | |

**Validation Rules:** weekday 0–6 unique; when not `is_closed`, both times required and `closes_at > opens_at`; the bulk-set endpoint replaces all seven rows wholesale, holding the `Company` row lock so concurrent replacements run one after the other.

**Soft Delete:** N/A — rows replaced by the bulk-set endpoint.

**Example:**
```json
{ "weekday": 0, "opens_at": "10:00:00", "closes_at": "19:00:00", "is_closed": false }
```
