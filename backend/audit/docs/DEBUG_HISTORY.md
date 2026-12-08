# Debug History — Audit

## 2026-09-27 — Raw SQL and `_base_manager` could still rewrite or delete audit events; date filters duplicated `core.querying`

**Endpoint/module:** `audit.migrations.0003_append_only_trigger`; `audit.views._clean_filters`, `audit.selectors.get_events` (`GET /api/v1/audit/events/`)
**Problem:** (1) The append-only guard lived only in the model layer, so `UPDATE`/`DELETE` issued as raw SQL or through `AuditEvent._base_manager` (a plain `Manager`) still succeeded. (2) The view and selector re-implemented the date and fiscal-year window (`_npt_day_start`, their own `YYYY/YY` regex and ISO date parsing) that `core.querying` already provides to every other app.
**Root cause:** (1) No database-level enforcement. (2) Audit predated `core.querying`, and the earlier fiscal-year fix kept its own copy because `narrow_to_window` lets explicit dates override the fiscal year while audit applies both.
**Changed files:** `migrations/0003_append_only_trigger.py`, `views.py`, `selectors.py`, `constants.py` (unused `DATE_FILTER_FORMAT` removed), `tests/test_audit.py`, `tests/test_transaction_safety.py` (new, PostgreSQL-only), `docs/DATA_CONTRACT.md`, `docs/SECURITY.md`, `docs/API.md`, `docs/INTEGRATION.md`
**Fix summary:** (1) A `RunPython` migration that, on PostgreSQL only, creates `audit_auditevent_refuse_change()` and a row-level `BEFORE UPDATE OR DELETE` trigger `audit_auditevent_append_only` raising `restrict_violation`; its reverse drops both; other backends skip it. Row-level so a statement matching no rows is not an error; TRUNCATE is untouched. `reset_dev_data` already preserves the table (it detects the blocked `QuerySet.delete`), and no seed or test path updates or deletes audit rows. (2) `_clean_filters` parses `date_from`/`date_to`/`fiscal_year` with `core.querying.parse_date_window`; `get_events` applies the fiscal year and the date range with two separate `narrow_to_window` calls, so they still intersect and both edges are NPT midnights, as before.
**Contract impact:** None to shapes or codes. A bad `fiscal_year` still returns 400 `VALIDATION_ERROR`; its message is now the shared one (`Must be a Nepali fiscal year as 'YYYY/YY', e.g. '2081/82'.`). With the core fix of the same day, a suffix that is not the following year (`2081/99`) is also refused.
**Tests added/updated:** `test_transaction_safety.AppendOnlyTriggerTests` (PostgreSQL-only: raw UPDATE, raw DELETE, `_base_manager` update and delete all raise; inserts still work). `TestFiscalYearFilter.test_fiscal_year_and_dates_both_apply` (pins the intersection before the refactor), `test_a_suffix_that_is_not_the_next_year_is_400`. Every existing audit test stays green.
**Notes for future AI:** If a future data fix ever must change an audit row, it needs a migration that disables the trigger for that statement, and that is a §28 approval, not a workaround. Keep the two `narrow_to_window` calls separate; merging them into one call changes the result when a date lies outside the fiscal year.

---

## 2026-09-27 — The "append-only" audit log could be rewritten with `update()` or `save()`

**Endpoint/module:** `audit.models.AuditEvent`, `audit.managers.AuditEventQuerySet`
**Problem:** `AuditEvent.objects.filter(...).update(...)`, `bulk_update()`, and `event.save()` on an existing row all succeeded. Any code path could silently rewrite the business audit log, which the docs called immutable ("rows are never updated").
**Root cause:** Only deletion was guarded: `QuerySet.delete()` and instance `delete()`. `core.policy_engine`'s append-only models also block `QuerySet.update()` and `save()` of an existing row, and the audit app had copied only half of that pattern.
**Changed files:** `audit/managers.py`, `audit/models.py`, `audit/tests/test_audit.py`, `audit/docs/DATA_CONTRACT.md`, `audit/docs/SECURITY.md`
**Fix summary:** `AuditEventQuerySet.update()` and `bulk_update()` raise `ImmutabilityError`. `bulk_update` is refused up front because Django's version runs `update()` inside `atomic(savepoint=False)`, which would also poison the caller's transaction. `AuditEvent.save()` raises when `_state.adding` is False, which covers `Model.save()` updating through the plain `_base_manager`. The code mirrors the policy engine's `AppendOnlyQuerySet` rather than importing it, because that one raises `PolicyImmutabilityError`. The grep for update paths over the whole backend (services, selectors, signals, management commands, migrations, other apps' tests) found none outside two audit test fixtures. Those were rewritten: `TestFiscalYearFilter._at` backdates by freezing `timezone.now` at insert, and the empty-facets test moved to its own class on a genuinely empty log, with a new blank-value test beside it.
**Contract impact:** None over HTTP; there is no audit write endpoint. Internally, any future attempt to update an audit row now fails loudly.
**Tests added/updated:** `TestRecordAndImmutability::test_bulk_update_blocked_and_row_unchanged`, `test_bulk_update_blocked_through_bulk_update`, `test_saving_an_existing_event_blocked_and_row_unchanged` (all three failed against the old code), `test_record_event_still_inserts`; `TestFacetsEndpoint::test_blank_values_are_not_offered`; `TestFacetsEmptyLog::test_empty_log_returns_empty_lists_not_an_error` (moved).
**Notes for future AI:** An append-only guard has three doors: `QuerySet.update`/`bulk_update`, `QuerySet.delete`, and instance `save`/`delete`. Guard all of them. Raw SQL and `_base_manager.filter().update()` still get past the model layer. Only a database trigger or a revoked `UPDATE` grant closes those, which needs a migration. *(Closed 2026-09-27: trigger added, see the entry above.)*

---

## 2026-09-26 — `?fiscal_year=` dropped the year's last days and shifted both boundaries by 5h45m

**Endpoint/module:** `GET /api/v1/audit/events/` (`audit.selectors.get_events`)
**Problem:** `?fiscal_year=2081/82` left out every event from Ashadh 31 and 32 2082, the last two days of the year. It also included events from the last 5¾ hours of the day before Shrawan 1 and left out the same span at the end. For example, an event at 00:10 NPT on Shrawan 1 was counted in the previous fiscal year.
**Root cause:** There were two causes.
1. `core.nepal.calendar.fiscal_year_gregorian_range` returned Ashadh 31 as the year's end, and this selector compared `created_at < end`. That dropped Ashadh 31 in every year, and Ashadh 32 as well in a 32-day year (see `core/docs/DEBUG_HISTORY.md`).
2. The selector compared the aware `created_at` column with plain `date` bounds. Django reads a plain date as UTC midnight, not Kathmandu midnight. `date_from`/`date_to` in the same function already converted through `_npt_day_start`; the fiscal-year branch did not.
**Changed files:** `audit/selectors.py`, `audit/tests/test_audit.py`
**Fix summary:** The fiscal-year bounds now go through `_npt_day_start`, so both edges are NPT midnights. The end is now exclusive and correct because the core helper was fixed. The `fiscal_year` + `date_from`/`date_to` behavior did not change: all the filters still apply together.
**Contract impact:** None to the response shape. `?fiscal_year=` now returns exactly the events of that fiscal year in Nepal time. `API.md` and `INTEGRATION.md` already described that behavior.
**Tests added/updated:** `audit/tests/test_audit.py::TestFiscalYearFilter` places events ten minutes on either side of both FY 2081/82 boundaries in NPT, and checks that exactly the two inside ones are returned. This test failed against the old code.
**Notes for future AI:** A `date` compared with a `DateTimeField` is not an error in Django. It is silently cast to UTC midnight. In this project, every date bound on a timestamp column must become an NPT midnight (`core.querying.narrow_to_window` does this). This selector keeps its own filter logic rather than calling that helper, because the helper lets an explicit `date_from`/`date_to` override `fiscal_year`, while audit applies both.
