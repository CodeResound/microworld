# FLOWS — Company

**Owner app:** `company`
**Updated:** 2026-09-26
**Purpose:** The user-flow binding layer for the company app — connects the product intent in
`concepts/company.txt` to the callable endpoints in `backend/company/docs/INTEGRATION.md`.
Authored and updated by the backend author in the same commit as any endpoint change (CLAUDE.md §36).

> **The smallest flow file in the project — deliberately.** The company app is one singleton profile
> and seven hour rows: no create/list/delete, no lifecycle, no pagination. Its public surface is not
> really a "journey" of its own — it is the material every storefront page's shell is built from
> (header, footer, open-now badge), so the visitor flow below is invoked implicitly by every screen
> the inventory flows describe.

---

## Flow: Read the store's face

- **Actor:** Anonymous visitor / Customer
- **Goal:** See who the store is, how to reach it, where it is, and whether it is open right now.
- **Entry point:** Store / About & Contact

**Steps** — each step binds a screen action to the endpoint that realizes it:

1. **Store / About & Contact** — the page (and every page's header/footer shell) loads the profile →
   `GET /api/v1/company/public/profile/` (`company.profile.read_public`)
   - **Requires state:** none — no auth (a sent token is ignored). The full shape comes back from the first request: `name` "Microworld" and every other field empty or `null` until an Admin fills them in.
   - **Side effects:** none. Render everything from this one response: profile fields, the "Visit store" link from `map_url` (else the map embed from `latitude`/`longitude`), a WhatsApp button from `whatsapp_number` (`https://wa.me/<digits>`; hidden when empty), the footer's PAN and VAT status (`pan_number`, `vat_registered`), the hours table, and the "open now" badge from `is_open_now` (`null` → hours not set, hide the badge — never recompute client-side).
   - *Failure — `RATE_LIMIT_EXCEEDED`:* back off per `Retry-After`; serve the cached shell.
2. **Store / About & Contact** — render the logos/hero the `media` map referenced (theme picks `logo_light` vs `logo_dark`) →
   `GET /api/v1/company/media/<field>/` (`company.profile.media`)
   - **Requires state:** the `media` map path is non-null (a `null` field means "not uploaded" — request nothing).
   - **Side effects:** none. Bytes are cacheable for a day (`Cache-Control: public, max-age=86400`). Use the `media` path exactly as given: its `?v=` changes when the image does, so the cache is never stale.
   - *Failure — `NOT_FOUND`:* the image was reset between the two calls — fall back to the text store name.

## Flow: Edit the store profile

- **Actor:** Admin
- **Goal:** Keep the store's public identity true — texts, contacts, map pin, socials, logos and hero.
- **Entry point:** Admin / Store settings

**Steps:**

1. **Admin / Store settings** — the profile form and the hours grid load the current values (incl. PAN — admin-only) →
   `GET /api/v1/company/admin/profile/` (`company.profile.read`). The response includes `hours`, so the grid needs no public-profile read.
   - **Requires state:** an administrator (`is_staff`) token.
   - **Side effects:** none.
2. **Admin / Store settings** — save the form; logo/hero slots attach files (multipart) →
   `PATCH /api/v1/company/admin/profile/` (`company.profile.update`)
   - **Requires state:** an administrator token; images JPEG/PNG/WEBP — logos ≤ 2 MB, hero ≤ 5 MB (validated by decoding, not extension).
   - **Side effects:** one central audit event **(cross-app: audit)**; the public profile and `media` paths change immediately — every storefront shell reflects it on next load. An image can be replaced (a new file part) or cleared (`null` in a JSON body); the old file is deleted either way.
   - *Failure — `VALIDATION_ERROR`:* per-field messages in `error.details` — show inline next to the field/upload slot (oversize or undecodable image is the common case).

## Flow: Set the business hours

- **Actor:** Admin
- **Goal:** Publish the weekly schedule the storefront's hours table and open-now badge run on.
- **Entry point:** Admin / Store settings

**Steps:**

1. **Admin / Store settings** — the hours grid (7 fixed rows, Monday=0 … Sunday=6; a "closed" toggle disables that row's time pickers) saves as one unit →
   `PUT /api/v1/company/admin/hours/` (`company.business_hour.set`)
   - **Requires state:** an administrator token; the grid must carry all 7 weekdays exactly once; open rows need both times with close after open (no overnight spans in V1).
   - **Side effects:** the whole week is replaced wholesale; one central audit event **(cross-app: audit)**; the public profile's `hours` and `is_open_now` update immediately.
   - *Failure — `COMPANY_HOURS_INVALID`:* the message names the offending weekday — highlight that row in the grid.
   - *Failure — `VALIDATION_ERROR`:* malformed time string — inline field error. Re-saving the grid is supported: each save replaces the whole week.

---

## Endpoint coverage

| `permission_key` | `METHOD /path` | Used by flow(s) | Notes |
|------------------|----------------|-----------------|-------|
| `company.profile.read_public` | `GET /api/v1/company/public/profile/` | Read the store's face | Also feeds every storefront page shell (header/footer) |
| `company.profile.media` | `GET /api/v1/company/media/<field>/` | Read the store's face | Raw bytes, 1-day cacheable; whitelist of 3 fields |
| `company.profile.read` | `GET /api/v1/company/admin/profile/` | Edit the store profile; Set the business hours | Adds `id`, `pan_number`, `updated_at`, `hours` |
| `company.profile.update` | `PATCH /api/v1/company/admin/profile/` | Edit the store profile | Multipart image uploads; audited |
| `company.business_hour.set` | `PUT /api/v1/company/admin/hours/` | Set the business hours | Wholesale 7-row replace; audited |

## Cross-app dependencies

- **This app references (outbound):**
  - **audit** — profile saves and hours saves each emit one central audit event through the audit
    `record_event` service — visible in the audit app's log screen, not through a company endpoint
    **(cross-app: audit)**.
- **Referenced by other apps (inbound):** the storefront layout — the Store screens described in
  `concepts/inventory_flows.md` — reads this app for its page shell: header/footer branding and the
  open-now badge come from `company.profile.read_public`, and the logos/hero bytes from
  `company.profile.media`. (Those flows predate this app and do not yet name these keys; the
  dependency runs through every Store screen's layout rather than any single flow step.)

When an endpoint here is added, changed, or deprecated, grep `concepts/*_flows.md` for its
`permission_key` and update every referencing flow in the same commit (the CLAUDE.md §36 ripple rule) —
not just this file.

## Open questions

- `StoreSetting` (typed key-value knobs) stayed unbuilt — the orders delivery fee remained per-order
  staff-entered. Revisit only when a real cross-app knob appears.
- Public "contact us" message submission (an inbox) is drafted out of V1 — owner to confirm if it
  ever lands, which would add a public write endpoint and a new flow here.
- No holiday/exception calendar behind `is_open_now` — festival closures read "open" until an Admin
  flips that weekday to closed.
