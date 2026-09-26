# Changelog

All notable changes to Microworld are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) on the deployed
application (`CLAUDE.md` §41.1) — which moves independently of the `/api/v1/`
prefix (§22).

This file is exempt from the §19.2 metadata-header and `Change History` rules: a
changelog *is* a change history (§41.9).

The release heading (`## [N.M.P]`) is one of the four places the version lives
and must agree with `VERSION`, `core.__version__`, and the annotated `vN.M.P`
tag (§41.2).

## [Unreleased]

### Added

- Nothing yet.

### Fixed

- `core.settings.development` raised `FileNotFoundError` when `.env.development`
  was absent, instead of falling back to the process environment the way
  `production.py` and `staging.py` already did. This broke the `policy-engine`
  CI job on every run since 2026-08-18. The `test` and `test-postgres` jobs
  failed for the same underlying reason — `test_settings_selection.py` asserted
  a repo-root `.env` fallback that cannot exist in CI, since §10 keeps every
  `.env` out of git. The test is now split on the fixture, so CI verifies the
  fail-closed half of the property rather than failing on the convenience half.
  See `backend/core/docs/DEBUG_HISTORY.md` (2026-09-14).
- `?fiscal_year=` filters now cover the whole Nepali fiscal year. The range
  helper returned Ashadh 31 as an exclusive end, which dropped the last day of
  every year, and the last two in a 32-day Ashadh (including the current FY
  2082/83). The audit log also compared the fiscal-year bounds against UTC
  midnight rather than NPT midnight, which moved both edges by 5h45m. See
  `backend/core/docs/DEBUG_HISTORY.md` and `backend/audit/docs/DEBUG_HISTORY.md`
  (2026-09-26).

### Deferred

<!--
The §41.8 deferral registry. Every `/release` readiness-audit finding triaged as
non-blocking is recorded here — one bullet per finding: what, why it was
deferred, and the suggested bump type. A later release either ships the item,
leaves it, or retires it with a reason. Silent deletion is forbidden.
-->

- Repo-root `deploy.md` and the `deploy/` configs do not exist yet, and neither
  does the `backend/core/docs/templates/DEPLOYMENT_TEMPLATE.md` they are
  instantiated from (§41.7). The first `/release` must author both. Until then
  `staging.yml` and `production.yml` upload their release bundles without those
  paths. (MINOR)
- `dev` does not contain `main`: pull requests #1 and #2 were merged on GitHub
  on 2026-08-18, so `main` carries two merge commits (`a69be60`, `65916cc`) that
  are not ancestors of `dev`. §41.5 step 1 preflights exactly this and will block
  the first `/release` until a `main` → `dev` merge-back pull request lands
  (§34's merge-back row). No content is at stake — `dev` already holds every
  change those merges brought in, and carries `orders` and `company` on top —
  only the ancestry. Do the merge-back before cutting anything. (PATCH)

[Unreleased]: https://github.com/CodeResound/microworld/compare/main...dev
