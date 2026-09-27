# Debug History — Audit

## 2026-09-27 — The "append-only" audit log could be rewritten with `update()` or `save()`

**Endpoint/module:** `audit.models.AuditEvent`, `audit.managers.AuditEventQuerySet`
**Problem:** `AuditEvent.objects.filter(...).update(...)`, `bulk_update()`, and `event.save()` on an existing row all succeeded. Any code path could silently rewrite the business audit log, which the docs called immutable ("rows are never updated").
**Root cause:** Only deletion was guarded: `QuerySet.delete()` and instance `delete()`. `core.policy_engine`'s append-only models also block `QuerySet.update()` and `save()` of an existing row, and the audit app had copied only half of that pattern.
**Changed files:** `audit/managers.py`, `audit/models.py`, `audit/tests/test_audit.py`, `audit/docs/DATA_CONTRACT.md`, `audit/docs/SECURITY.md`
**Fix summary:** `AuditEventQuerySet.update()` and `bulk_update()` raise `ImmutabilityError`. `bulk_update` is refused up front because Django's version runs `update()` inside `atomic(savepoint=False)`, which would also poison the caller's transaction. `AuditEvent.save()` raises when `_state.adding` is False, which covers `Model.save()` updating through the plain `_base_manager`. The code mirrors the policy engine's `AppendOnlyQuerySet` rather than importing it, because that one raises `PolicyImmutabilityError`. The grep for update paths over the whole backend (services, selectors, signals, management commands, migrations, other apps' tests) found none outside two audit test fixtures. Those were rewritten: `TestFiscalYearFilter._at` backdates by freezing `timezone.now` at insert, and the empty-facets test moved to its own class on a genuinely empty log, with a new blank-value test beside it.
**Contract impact:** None over HTTP; there is no audit write endpoint. Internally, any future attempt to update an audit row now fails loudly.
**Tests added/updated:** `TestRecordAndImmutability::test_bulk_update_blocked_and_row_unchanged`, `test_bulk_update_blocked_through_bulk_update`, `test_saving_an_existing_event_blocked_and_row_unchanged` (all three failed against the old code), `test_record_event_still_inserts`; `TestFacetsEndpoint::test_blank_values_are_not_offered`; `TestFacetsEmptyLog::test_empty_log_returns_empty_lists_not_an_error` (moved).
**Notes for future AI:** An append-only guard has three doors: `QuerySet.update`/`bulk_update`, `QuerySet.delete`, and instance `save`/`delete`. Guard all of them. Raw SQL and `_base_manager.filter().update()` still get past the model layer. Only a database trigger or a revoked `UPDATE` grant closes those, which needs a migration.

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
