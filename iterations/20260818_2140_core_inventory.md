# Iteration — 2026-08-18 21:40 · `superadmin_only_gate_20260818_2140`

The eight structural catalogue deletes become superadmin-only. No endpoint is added, removed, or
re-pathed; eight change who may call them.

## Core (policy engine)

## 1. Module
- **Name:** core.policy_engine · **Base path:** `/api/v1/policy/` · **Auth:** unchanged

## 2. Conventions
Unchanged.

## 3. Models

**PolicyEndpoint** — gains `requires_superadmin` (boolean, default `false`). It marks an endpoint
reachable only by the superadmin authority. It is **metadata, not the gate**: enforcement is
`core.permissions.require_superadmin` called in the view, and the two are held in agreement by
`core/policy_engine/tests/test_superadmin_enforcement.py`, which drives each flagged route with a
real admin token and fails if it is not refused.

## 4. Enums
No enums added or changed.

## 5. Dependency order
Unchanged.

## 6. Endpoints
No endpoints added, changed, or retired. The seven policy read endpoints now surface
`requires_superadmin` wherever they serialize an endpoint.

## 7. Flows
No flow changes.

## 8. Gaps
- The flag is discoverable but not self-enforcing: a new superadmin-only endpoint must both declare
  it and call the gate. The enforcement test is what makes the omission loud rather than silent.

---

## Inventory

## 1. Module
- **Name:** inventory · **Base path:** `/api/v1/inventory/` · **Auth:** unchanged for every endpoint
  except the eight below.

## 2. Conventions
`PERMISSION_DENIED` (403) now has a second cause on this surface: a signed-in admin calling a
superadmin-only endpoint. Anonymous callers still get 401, so the two remain distinguishable.

## 3. Models
No model change.

## 4. Enums
No enum change.

## 5. Dependency order
Unchanged.

## 6. Endpoints

### Structural deletes — superadmin only
**Use it when:** the owner removes a catalogue record permanently.
**Methods:**
- `DELETE /api/v1/inventory/departments/<pk>/` (`inventory.department.delete`)
- `DELETE /api/v1/inventory/categories/<pk>/` (`inventory.category.delete`)
- `DELETE /api/v1/inventory/brands/<pk>/` (`inventory.brand.delete`)
- `DELETE /api/v1/inventory/product-types/<pk>/` (`inventory.product_type.delete`)
- `DELETE /api/v1/inventory/attributes/<pk>/` (`inventory.attribute.delete`)
- `DELETE /api/v1/inventory/attribute-values/<pk>/` (`inventory.attribute_value.delete`)
- `DELETE /api/v1/inventory/products/<pk>/` (`inventory.product.delete`)
- `DELETE /api/v1/inventory/variants/<pk>/` (`inventory.variant.delete`)
**Send:** none
**Returns:** message-only envelope on success
**Notes:**
- An admin session receives 403. A client should not render the control — read `requires_superadmin`
  from the exported registry, or `x-requires-superadmin` from the OpenAPI doc, rather than hardcoding
  the list.
- The gate fires **before** the record lookup, so a refused caller gets 403 and never learns whether
  the record exists.
- `DELETE /images/<pk>/` and `DELETE /related/<pk>/` are deliberately **not** restricted — removing a
  bad photo is routine upkeep and should not require the owner.
**Errors:**
- `PERMISSION_DENIED` (403) — the caller is not superadmin.

## 7. Flows
`concepts/inventory_flows.md` unchanged in structure; no `permission_key` moved, so the §36.1 ripple
check found nothing in other apps' flow files.

## 8. Gaps
- Archive remains available to an admin, which is the intended escape hatch: an admin who cannot
  delete a published product can still take it off the storefront.

## Files changed

- `core/policy_engine/models.py` + migration `0007_add_requires_superadmin`
- `core/policy_engine/{services,lifecycle,exporters}.py` — plumb the flag; the reconciliation compares
  booleans rather than testing truthiness, so the flag can be cleared (§35 rule 16)
- `core/permissions.py` — new; `require_superadmin`
- `core/policy_engine/tests/test_superadmin_enforcement.py` — new
- `core/policy_engine/docs/{registry_schema.json,registry_export.json,openapi.json}` — regenerated
- `inventory/views.py` — three delete handlers gated (they back all eight endpoints)
- `inventory/registry.py` — eight declarations flagged
- `inventory/tests/{test_taxonomy,test_products,test_variants_stock}.py` — delete tests act as
  superadmin; a new test asserts an admin may update but not delete a department
- `core/policy_engine/docs/DATA_CONTRACT.md`, `inventory/docs/{API,INTEGRATION}.md`,
  `core/docs/INTEGRATION.md`, `ROADMAP.md`

## Verification

- `sync_policy_registry` run twice against the unchanged registry: changelog rows 461 → 461 (§35 rule 16).
- Enforcement test verified **red** by removing one gate: it failed naming each of the six affected
  permission keys.
- 552 passed / 12 skipped on SQLite, 564 on PostgreSQL, `validate_policy_engine --strict` passes.
