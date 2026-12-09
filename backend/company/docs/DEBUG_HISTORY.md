# Debug History — Company

## 2026-12-08 — Store-profile images kept their metadata and the uploader's file name

**Endpoint/module:** `PATCH /api/v1/company/admin/profile/` (`company.serializers` image validation)
**Problem:** Logos and the hero image were validated, then stored as uploaded: EXIF (a phone photo's GPS position, the camera serial) went to disk and out through the public media stream, and the client's file name became the storage name. Inventory and content images have been re-encoded without metadata since 2026-09-27 and 2026-12-08.
**Root cause:** The company serializer called `validate_image_upload` but never `sanitized_image_upload`, which the other apps' serializers call next.
**Changed files:** `company/serializers.py`, `company/tests/test_company.py`
**Fix summary:** The serializer replaces each accepted image with `sanitized_image_upload(file, format)`: re-encoded without metadata, named `<uuid4 hex>.<extension>`.
**Contract impact:** None; the stored bytes and name differ. `API.md` §1.2 upload block updated.
**Tests added/updated:** `test_company.py::CompanyImageClearingTests::test_an_upload_is_stored_without_metadata_under_a_generated_name` (failed before the fix).
**Notes for future AI:** Every image upload goes validate → sanitize. A new upload field that skips the second step publishes the uploader's metadata.

---

## 2026-09-27 — The one-row profile could become two, and concurrent writes lost data or failed

**Endpoint/module:** `GET`/`PATCH /api/v1/company/admin/profile/`, `PUT /api/v1/company/admin/hours/` (`company.services.get_or_create_company`, `update_company`, `set_business_hours`)
**Problem:** Three races on the singleton:
1. Two concurrent first admin reads could each find no row and each insert one; `Company.objects.first()` then returned either row, so edits could land on one and reads come from the other.
2. `update_company` saved every column from a row it had not locked, so two admins saving different fields at once could overwrite each other's change.
3. Two concurrent hours `PUT`s both deleted the old rows and inserted seven new ones; the second hit the unique `weekday` constraint and returned a 500.
**Root cause:** The singleton was a rule of the service only, with no database constraint behind it, and the write paths took no lock.
**Changed files:** `company/models.py`, `company/constants.py`, `company/services.py`, `company/migrations/0003_company_singleton_constraint.py`, `company/tests/test_company.py`, `company/tests/test_transaction_safety.py`
**Fix summary:** `Company.singleton_key` (always 1) with `uniq_company_singleton` and `chk_company_singleton_key`; the migration removes only empty duplicate rows and stops, deleting nothing, if two rows hold data. `get_or_create_company` reuses `selectors.get_company` and creates with `get_or_create`, which falls back to the winner's row on the unique violation. `update_company` locks the row and saves with `update_fields`; `set_business_hours` locks the row before replacing the hours.
**Contract impact:** None to response shapes. `DATA_CONTRACT.md` §1/§2 (new column and constraints, migration notes) and `API.md` (singleton note, §1.3, §2.1). The API note that a public GET could create the row, wrong since 2026-09-26, is corrected.
**Tests added/updated:** `SingletonIntegrityTests` (a second row is refused — failed before; an update writes only the sent columns — failed before, every column was in the `UPDATE`); `SingletonMigrationTests` (empty duplicates keep the oldest; the row holding data is kept; two rows holding data stop the migration). PostgreSQL-only `test_transaction_safety.py::ConcurrentSingletonTests` (two first reads create one row; two concurrent hours replacements both succeed).
**Notes for future AI:** A singleton enforced only in application code is a race waiting for two requests. Give it a database constraint, and lock the row on every write path.

---

## 2026-09-26 — The public profile refused a shopper's token and returned a partial shape before the first save

**Endpoint/module:** `GET /api/v1/company/public/profile/`, `GET /api/v1/company/media/<field>/` (`company.views.CompanyPublicView`, `CompanyMediaView`)
**Problem:** The storefront reported two defects (ROADMAP.md §18, requests 0.1 and 0.5).
1. A signed-in shopper's customer token got 401 `AUTHENTICATION_FAILED` from both public routes.
2. With no profile row yet, the public profile returned only `{ "hours": [], "is_open_now": null }`. Every other documented field was missing, so the storefront filled the gaps itself (`normaliseCompany`). `INTEGRATION.md` also claimed the first public read created the row, which the view deliberately never does.
**Root cause:**
1. Both views set `AllowAny` but no `authentication_classes`, so the project's staff authenticator ran first and rejected a token it could not read (the inventory entry of the same date has the details).
2. The no-row branch returned a hand-written stub instead of the serializer's shape. The contract text dated from an earlier draft that used `get_or_create_company` on the read path.
**Changed files:** `company/views.py`, `company/services.py`, `company/constants.py`, `company/registry.py`, `company/tests/test_company.py`, `core/tests/test_public_routes_ignore_tokens.py`
**Fix summary:** Both views declare `authentication_classes: list = []`. With no row, the view serializes an **unsaved** `Company(name=DEFAULT_COMPANY_NAME)` through `CompanyPublicSerializer`, so the empty response is the same shape as the real one and nothing is written. The default name moved to `company.constants.DEFAULT_COMPANY_NAME`, which the service also uses when it creates the row.
**Contract impact:** Additive: the empty response gains every documented field. `API.md` §1.1 and `INTEGRATION.md` §7 describe the defaults, and the false "lazily creates the row" note is removed.
**Tests added/updated:** `company/tests/test_company.py::test_public_profile_has_its_full_shape_before_the_first_save`; the public routes in `core/tests/test_public_routes_ignore_tokens.py`.
**Notes for future AI:** An "empty" response should come from the same serializer as the full one, fed an unsaved default instance. A hand-built stub drifts the moment the serializer gains a field.

---

## 2026-09-26 — Cleared and replaced store images stayed on disk, and the contract said they could not be cleared

**Endpoint/module:** `PATCH /api/v1/company/admin/profile/` (`company.services.update_company`)
**Problem:** Replacing `logo_light`, `logo_dark` or `hero_image` left the old file in `MEDIA_ROOT/company/` for good. Sending `null` cleared the image, although `API.md` and `INTEGRATION.md` said `null` was rejected, and it left the file behind too.
**Root cause:** Django never deletes a `FileField`'s previous file, and the service simply assigned the new values. The contract's "`null` is rejected" was written from intent, not checked: the model fields are nullable, so the `ModelSerializer` accepts `null`.
**Changed files:** `company/services.py`, `company/tests/test_company.py`
**Fix summary:** `update_company` records each sent image field's old file name and, once the row is saved, deletes a file that was cleared or replaced in `transaction.on_commit`. A rolled-back update keeps both the reference and the file.
**Contract impact:** None to response shapes. `API.md` §1.3, `INTEGRATION.md` §7/§9, `DATA_CONTRACT.md` §1 and the flows now say `null` clears an image and the old file is deleted.
**Tests added/updated:** `CompanyImageClearingTests`: clearing purges only that file; replacing purges the old file; an unrelated edit keeps every file; a rolled-back update keeps the file.
**Notes for future AI:** The same defect was fixed for brand logos earlier the same day (`inventory/docs/DEBUG_HISTORY.md`). Any new file field needs the purge on clear, replace and delete. And check a "rejected" claim against the serializer before writing it: a nullable model field makes its serializer field nullable.

---

## 2026-08-18 — Weekly hours were writable only once; service bypassed Unicode normalization

**Endpoint/module:** `PUT /api/v1/company/admin/hours/` (`company.views.BusinessHoursAdminView`, `company.serializers`), `company.services.update_company`
**Problem:** Two defects found by the consumer-documentation review of this app, both silent in the original test pass. (1) The weekly-hours bulk PUT succeeded exactly once. On any later save it returned `VALIDATION_ERROR` (400) complaining that `weekday` already exists, so a store could never *change* its opening hours through the API — only set them on an empty table. (2) `services.update_company` applied no Unicode normalization, so a caller reaching the service directly (management command, another service, shell) could persist unnormalized text, which §39.2 exists to prevent.
**Root cause:** (1) `BusinessHour.weekday` is `unique=True`, and the endpoint deserialized with a `ModelSerializer`. DRF attaches a `UniqueValidator` to unique model fields automatically, and validation runs *before* the view calls the service — but it is the service that clears the previous week. So the incoming rows were checked against rows that were about to be deleted, and collided with them every time. The first-ever save passed only because the table was empty. The original test set hours once and asserted success, which is exactly the case that works. (2) §39.2 asks for the serializer normalization to be *mirrored* in the service layer; only the serializer had it.
**Changed files:** `company/serializers.py` (new `BusinessHourWriteSerializer`), `company/views.py`, `company/services.py`, `company/tests/test_company.py`
**Fix summary:** (1) The write path now uses `BusinessHourWriteSerializer`, a plain `Serializer` that validates field shapes only and carries no model-bound uniqueness check; the week-level rules (exactly one row per weekday 0–6, `closes_at > opens_at` unless closed) belong to `services.set_business_hours`, which owns the delete-then-insert and therefore can see the correct state. The read shape stays a `ModelSerializer`. (2) `update_company` normalizes `name`/`tagline`/`description`/`address`/`traffic_note` before assignment, mirroring `CompanyAdminSerializer.validate()`.
**Contract impact:** None to the HTTP contract — the endpoint always intended to be re-settable. `API.md` and `INTEGRATION.md` had documented the failure as a known defect; those notes are removed and replaced with the design note explaining why the write serializer is deliberately not a `ModelSerializer`.
**Tests added/updated:** `test_hours_can_be_reset` (sets the full week twice and asserts the second save wins) — this is the case the original suite missed. Existing hour-validation tests unchanged.
**Notes for future AI:** A `ModelSerializer` over a model with a `unique` field is the wrong tool for any *replace-the-whole-set* endpoint: DRF's implicit `UniqueValidator` sees the rows the service is about to delete. Either deserialize with a plain `Serializer` (done here) or clear the set before validating. Any future bulk-replace endpoint in this project should follow the same pattern, and its test must save **twice** — saving once passes with the bug present.
