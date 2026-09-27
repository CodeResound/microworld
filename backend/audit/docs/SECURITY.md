# Security — Audit

**Owner app:** `audit`
**Version:** 1.3.0
**Status:** Active
**Created:** 2026-07-22

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-07-22 | AI (Claude Opus 4.8) | Initial security notes — immutable central audit log |
| 1.1.0 | 2026-09-26 | AI (Claude Opus 5.5) | §3 stale `staff`-tier wording replaced |
| 1.2.0 | 2026-09-27 | AI (Claude Opus 5.5) | §1 updates are now blocked in code (`QuerySet.update()`/`bulk_update()`, `save()` of an existing row); before, only deletion was |
| 1.3.0 | 2026-09-27 | AI (Claude Opus 5.5) | §1 PostgreSQL trigger refuses UPDATE and DELETE on the table, closing raw SQL and `_base_manager` |

---

## §1 Immutability

`AuditEvent` is append-only. Its `QuerySet.delete()`, `QuerySet.update()`,
`QuerySet.bulk_update()`, instance `delete()`, and `save()` on an existing row all raise
`ImmutabilityError`; only inserts succeed. (Until 2026-09-27 only deletion was blocked, so
an update could silently rewrite an event — `docs/DEBUG_HISTORY.md`.) Raw SQL and Django's
plain `_base_manager` bypass the model-layer guard, so the database enforces it too: on
PostgreSQL a row-level `BEFORE UPDATE OR DELETE` trigger (`audit_auditevent_append_only`,
migration `audit.0003_append_only_trigger`) refuses any statement that would change or
remove a row, whatever issued it. TRUNCATE is not blocked (the test runner flushes with
it, and it needs the table owner); a database superuser can still drop the trigger. There
is no write API — events are
appended only through `audit.services.record_event`, called by other apps in-process.
The Django admin registration for `AuditEvent` disables add/change/delete. This makes
the audit log a trustworthy accountability record: once written, an event cannot be
altered or removed through the application. (`reset_dev_data` detects the blocked
bulk delete and preserves the table, like every append-only log in the project.)

## §2 No secrets, no record copies

Events store references — actor and affected record as `type + UUID` (+ a preserved
label), never foreign keys or copies of the underlying identity, document, or file
content. Passwords, hashes, tokens, OTP/MFA secrets, and full document/file bodies are
never written to `changes`, `metadata`, `reason`, or `summary` (§17). The `changes`
map carries only the minimal before/after values needed for accountability, subject to
the emitting app's privacy scope. Because there are no FKs, attribution survives even a
hard delete of the referenced user.

## §3 Read access — Admin/Superadmin only

The read endpoints require an authenticated user with `is_staff` (Admin/Superadmin);
Both staff tiers carry `is_staff`. This is the interim access pattern (§9): 401
when unauthenticated, 403 when authenticated but not staff. (The `staff` tier this
section once excluded was removed on 2026-08-18.)

## §4 Federated, best-effort emission

Emitting apps keep their own authoritative logs (e.g. `authenticate.AuthEvent`) and
*also* emit to audit. The central emit is best-effort: `authenticate` wraps its
`audit.services.record_event` call so a failure is logged and swallowed, never breaking
the triggering authentication action. The trade-off is explicit — the per-app log is
the source of truth for its own domain; the central audit is the cross-app aggregate,
and a rare emit failure loses a central copy but not the authoritative per-app record.

## §5 AI provenance

When an action is AI-generated, the event carries `actor_type = "ai"` and AI provenance
in `metadata` (model identifier, prompt/template version) per §38, so automated changes
are as attributable as human ones.

## §6 Deferred (later phases)

Tamper-evidence beyond application immutability (e.g. cryptographic hash chaining),
external SIEM export, real-time alerting/streaming, arbitrary date-range and free-text
filtering, and own-scope Staff read access are deferred to later, separately
approved work.
