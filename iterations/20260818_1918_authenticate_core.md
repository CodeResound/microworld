# Session 20260818_1918 — authenticate, core

Branch `add_postgres_test_gate_20260818_1918`. Review of five reported defects in `authenticate`. Four were not defects — they are deliberate, accurately documented product gaps whose "fix" would be new features behind §28 approval. The fifth was real: two PostgreSQL-only fixes shipped in the 2026-08-01 audit had no test that could fail against the unfixed code, because the suite runs only on SQLite. **No endpoints were added, changed, or retired. No source behaviour changed.**

## Verdict on the five reports

1. **No self-service profile edit** — not a defect. Accurately documented in `INTEGRATION.md` §9 as a candidate for a later phase. Building it is a new endpoint (§28 items 5, 8).
2. **No email-based password recovery** — not a defect, and the report overstates it: manager-driven reset (`POST /users/<id>/reset-password/`) and self-change (`POST /password/change/`) both exist. What is absent is *forgot-password* recovery for a user who cannot authenticate, which needs an email transport this project does not have.
3. **MFA recovery is manager-only** — not a defect. A deliberate concept decision, documented as such; TOTP-only with no backup codes.
4. **Hierarchy is one tier deep / no machine-client token issuance** — not a defect. The tier depth is the authority model by design; machine-client issuance is an unbuilt feature, correctly listed as a gap rather than claimed.
5. **PostgreSQL-only coverage gap** — **valid, and fixed.** See below.

## Authenticate

## 1. Module
- Name: authenticate — no endpoint changes

## 2.–7.
- No convention, model, enum, dependency-order, endpoint, or flow changes. Test coverage and documentation only.
- `tests/test_transaction_safety.py` (new) holds two PostgreSQL-only regression classes for fixes that previously had none that could fail:
  - `CentralAuditEmitSavepointTests` — a failing `audit.services.record_event` must not roll back its caller's write. One case per `@transaction.atomic` caller (`create_managed_account`, `update_managed_account`, `block_account`, `restore_account`, `admin_reset_password`), plus a case asserting the failure is swallowed and logged, plus a control asserting the PostgreSQL abort semantics are live in the test environment so the rest cannot pass vacuously.
  - `ConcurrentRefreshRotationTests` — the real two-thread refresh race, previously only asserted at the level of the compiled SQL. Determinism comes from pausing the first rotation while it holds the row lock and polling `pg_stat_activity` until the second backend is genuinely parked on it.
- Both classes guard on `connection.vendor == "postgresql"` and skip under the default SQLite run rather than passing vacuously.
- `docs/DEBUG_HISTORY.md` — new 2026-08-18 entry; the two 2026-08-01 entries had their now-stale "no test can prove it" / SQLite-only notes retired in the same change (§27 item 10).

## 8. Gaps
- Reports 1–4 above remain open by design and stay listed in `INTEGRATION.md` §9. Nothing in this session narrowed them.
- The new tests cover the five documented `@transaction.atomic` callers of `_emit_to_central_audit`. A sixth caller added later gets no coverage automatically — nothing mechanically enforces the pairing.

## Core

## 1. Module
- Name: core (settings + CI runner) — no endpoint changes

## 2.–7.
- No API surface change. `core/settings/testing_postgres.py` (new) runs the existing suite against a real PostgreSQL. Connection settings come from `TEST_DB_*`/`DB_*` in the environment, falling back to the repo-root `.env.development`; Django creates and drops a `test_`-prefixed database, so no developer database is touched.
- `scripts/ci.sh` gains a `test-postgres` stage and includes it in the default stage list. `.github/workflows/ci.yml` gains a matching `test-postgres` job with its own Postgres 16 service. `.githooks/pre-push` runs the stage whenever a database is reachable, and skips it with a warning when one is not — the same posture the `policy` stage already had.
- `requirements/README.md` — the "the test suite runs on SQLite and that is a real coverage gap" note is rewritten to describe the two-engine setup that now exists.

## 8. Gaps
- The full suite (554 tests) passes on PostgreSQL today, so `test-postgres` runs all of it. If a test ever becomes engine-specific in the other direction, the stage has no mechanism to express that.
- The new CI job is not automatically a required status check — GitHub branch protection has to be told about `test-postgres` by hand, or a red run on it will not block a merge.
- `pg_trgm`, collation, and `FOR UPDATE ... OF` were listed alongside the two fixed defects as SQLite blind spots. They are now *exercised* by the Postgres run, but no test targets them specifically.
