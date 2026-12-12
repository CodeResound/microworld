# Session 20261212_0050 — core, promotions

Branch: `feature/campaign_image_description_20261212_0050`
Scope: a promotions campaign gains a plain-text description and a banner image (owner request 2026-12-12). Both appear on the admin and public campaign shapes. A new public image stream serves the image while the campaign is live; staff can preview it in any state.

## Core


## 1. Module

- Name: Core
- Base path: `/api/v1/`
- Auth: the token-reading public media routes now number six (promotions' campaign image stream added).

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No core endpoints were created or modified this session. The `storefront_media` throttle (600/minute/IP) now also covers `GET /api/v1/promotions/campaigns/<id>/image/`.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Promotions


## 1. Module

- Name: Promotions
- Base path: `/api/v1/promotions/`
- Auth: admin endpoints need an administrator token; `public/…` endpoints and the campaign image stream are public (the stream also reads a staff token for previews).

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.
- Uploads: a campaign's `image` is sent as `multipart/form-data`; JPEG, PNG or WEBP, at most 5 MB; `null` clears it.

## 3. Models

**CampaignAdmin** — gains `description` and `image_url?`: `{ id, name, code, headline, description, image_url?, starts_at, … }`
- `description` is `""` when not given; plain text up to 2000 characters.
- `image_url` is a root-relative, versioned path to the image stream, or null.

**CampaignPublic** — `{ name, code, headline, description, image_url?, starts_at, ends_at, ends_at_bs:json, product_count }`

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Campaigns — `/api/v1/promotions/admin/campaigns/`

**Use it when:** an administrator writes a campaign's description or uploads its banner.

**Methods:**
- `POST /api/v1/promotions/admin/campaigns/`
- `PATCH /api/v1/promotions/admin/campaigns/<id>/`
- `GET /api/v1/promotions/admin/campaigns/`
- `GET /api/v1/promotions/admin/campaigns/<id>/`

**Send (create/update):**
- `description` (optional, at most 2000 characters)
- `image` (optional file, multipart; `null` clears it)

**Returns:** CampaignAdmin | list[CampaignAdmin]

**Notes:**
- A replaced or cleared image file is deleted; deleting the campaign deletes its image.

**Errors:**
- `VALIDATION_ERROR` (400) — a description over 2000 characters, or an image that is not a JPEG, PNG or WEBP within 5 MB.

### Live campaigns — `/api/v1/promotions/public/campaigns/`

**Use it when:** the home deals strip shows a campaign's banner and description.

**Methods:**
- `GET /api/v1/promotions/public/campaigns/`

**Send (create/update):** none

**Returns:** list[CampaignPublic]

**Errors:**
- none

### Campaign image — `/api/v1/promotions/campaigns/<id>/image/`

**Use it when:** loading a campaign's banner from its `image_url`.

**Methods:**
- `GET /api/v1/promotions/campaigns/<id>/image/`

**Send (create/update):** none

**Returns:** the image file (not JSON).

**Notes:**
- Public only while the campaign is live; a staff token previews it in any state.
- Public responses are cacheable for a day; staff previews are not cached.

**Errors:**
- `NOT_FOUND` (404) — unknown or malformed id, no image, or not live for a non-staff caller.

## 7. Flows

**Show a deals strip with its banner**
1. `GET /api/v1/promotions/public/campaigns/` → list[CampaignPublic]; show `headline`, `description`, countdown.
2. If `image_url` is not null, load it.
   - `NOT_FOUND` → render the strip without a banner.

**Give a campaign a banner**
1. `POST /api/v1/promotions/admin/campaigns/` → CampaignAdmin `id`.
2. `PATCH /api/v1/promotions/admin/campaigns/<id>/` multipart `image=<file>` → CampaignAdmin with `image_url`.
   - `VALIDATION_ERROR` on `image` → choose a JPEG, PNG or WEBP up to 5 MB.
3. Preview it from `image_url` with the staff token attached.

## 8. Gaps

- No alt-text field and no image size guidance; the server neither crops nor resizes.
