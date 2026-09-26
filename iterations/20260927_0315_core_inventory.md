# Session 20260927_0315 — core, inventory

Branch: `feature/storefront_media_profile_20260927_0315`
Scope: Phase 7 of the storefront-requests track (ROADMAP.md §18), inventory part: category and brand landing content (storefront 2.12), product video (2.13) and image widths (2.14). The company-profile part of Phase 7 follows in its own session.

## Core

## 1. Module

- Name: Core
- Base path: `/api/v1/`
- Auth: unchanged this session.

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

No endpoints were added, changed, or retired this session.

## 7. Flows

No flows were added or changed.

## 8. Gaps

- none

## Inventory

## 1. Module

- Name: Inventory
- Base path: `/api/v1/inventory/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: the product image stream takes `w` (`320` | `640` | `1024`).

## 3. Models

**Category (admin)** — gains `image?`, `image_url?`, `meta_title`, `meta_description`.

**NavDepartment** — each category gains `image_url?`, `meta_title`, `meta_description`.

**Brand (admin)**, **BrandPublic** — gain `meta_title`, `meta_description`.

**ProductAdminDetail**, **ProductDetailPublic** — gain `video_url` (`""` or an https link).

## 4. Enums

- Product image width `w`: 320 | 640 | 1024

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

### Category image — `/api/v1/inventory/categories/<id>/image/`

**Use it when:** the header image of a category's listing.
**Methods:**
- `GET /api/v1/inventory/categories/<id>/image/`
**Send (create/update):** none
**Returns:** raw image bytes
**Notes:**
- Public for an active category; a staff session may preview an inactive one.
**Errors:**
- `NOT_FOUND` (404) — unknown or inactive category, or no image.

### Product image file — `/api/v1/inventory/images/<id>/file/`

**Use it when:** product grids (`srcset` with the three widths) and the gallery.
**Methods:**
- `GET /api/v1/inventory/images/<id>/file/?w=320`
**Send (create/update):** none
**Returns:** raw image bytes; WebP with `w`
**Notes:**
- The original is served when it is not wider than `w`.
**Errors:**
- `VALIDATION_ERROR` (400) — any other `w`.

### Categories, brands and products (admin) — `/api/v1/inventory/categories/`, `/api/v1/inventory/brands/`, `/api/v1/inventory/products/`

**Use it when:** editing listing headers, SEO text and product videos in the admin portal.
**Methods:**
- `POST`/`PATCH /api/v1/inventory/categories/[<id>/]`
- `POST`/`PATCH /api/v1/inventory/brands/[<id>/]`
- `POST`/`PATCH /api/v1/inventory/products/[<id>/]`
**Send (create/update):**
- category: `image` (multipart file, or `null` to remove), `meta_title`, `meta_description`
- brand: `meta_title`, `meta_description`
- product: `video_url` (empty or https)
**Returns:** unchanged shapes with the new fields
**Errors:**
- `VALIDATION_ERROR` (400) — a rejected image file, over-long SEO text, or a non-https `video_url`.

## 7. Flows

**Category listing header**
1. `GET /api/v1/inventory/public/navigation/` → the category's `description`, `image_url`, `meta_title`, `meta_description`.
2. `GET <image_url>` → the header image.

## 8. Gaps

- Image copies for images uploaded before this release appear once an operator runs `build_image_derivatives`; until then `?w=` serves the original.
