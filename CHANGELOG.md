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
