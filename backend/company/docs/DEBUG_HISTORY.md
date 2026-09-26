# Debug History — Company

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
