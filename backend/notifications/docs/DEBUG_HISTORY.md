# Debug History — Notifications

**Owner app:** `notifications`
**Version:** 1.2.0
**Status:** Active
**Created:** 2026-09-26

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.2.0 | 2026-09-27 | AI (Claude Opus 5.5) | A re-claimed row is no longer overwritten by the first worker; the undeliverable-address error no longer carries the address; announcement counts and cancel get an index |
| 1.1.0 | 2026-09-27 | AI (Claude Opus 5.5) | Four worker fixes from the security-hardening audit: claim priority, fan-out pacing and bad-address isolation, cancel-safe finish, and step isolation with release on stop |
| 1.0.0 | 2026-09-26 | AI (Claude Opus 5.5) | Created with the app; no fixes recorded yet |

---

## 2026-09-27 — One failing worker step stopped all mail, and a stop left claimed rows stranded

**Endpoint/module:** `run_email_worker` (`notifications/management/commands/run_email_worker.py`), `services.release_claims`
**Problem:** One `try` covered the whole cycle. If `resolve_recovery_requests` or `expand_announcements` raised (for example an announcement chunk failing every cycle), `claim_due` and `deliver` never ran, so no mail went out at all, including login codes and password resets. The failure was written to stderr as the exception class only, with no traceback. Separately, on SIGTERM or SIGINT the loop broke out of the batch and exited, leaving every claimed but unsent row in `sending` until `requeue_stuck` picked it up 10 minutes later, long enough for a login code to expire.
**Root cause:** The cycle's steps were not isolated from each other, and the stop path had no step that handed claims back.
**Changed files:** `management/commands/run_email_worker.py`, `services.py` (`release_claims`), `tests/test_services.py`
**Fix summary:** Each step (`resolve_recovery_requests`, `expand_announcements`, `requeue_stuck`, `claim_due`, and each `deliver`) runs in its own `try` via `Command._step`, which logs with `logger.exception` (step name only, no recipient data) and continues, so claim and delivery always run. The delivery loop tracks how far it got. On a stop, or on any exit from the loop, `services.release_claims(ids)` puts the rows not reached back to `queued` with `claimed_at` cleared, but only rows still `sending`, so a row cancelled meanwhile stays cancelled.
**Contract impact:** None to endpoints or shapes. Operator-visible: tracebacks now reach the log, and a restart no longer delays claimed mail by 10 minutes.
**Tests added/updated:** `test_services.WorkerLoopTests.test_a_failing_step_is_logged_and_mail_still_goes_out`, `test_rows_claimed_but_not_sent_are_released_when_stopping`, `test_releasing_claims_never_resurrects_a_cancelled_row`. All three verified to fail against the pre-fix code.
**Notes for future AI:** The message being sent when a stop arrives is finished, not abandoned, so a stop takes at most one SMTP timeout. `logger.exception` includes the exception message. Do not let a worker step raise an exception whose message holds an address or a secret (`_check_address`'s `UndeliverableAddressError` does hold the address and is caught inside the fan-out for that reason). *(Superseded 2026-09-27: the message no longer holds the address; see the last entry.)*

---

## 2026-09-27 — A row cancelled mid-send could be requeued and sent to a deleted or unsubscribed customer

**Endpoint/module:** `services.deliver` / `services._finish`
**Problem:** `deliver` loaded the row, sent it through SMTP, then saved the whole in-memory copy. `cancel_queued_for_account` (unsubscribe, account deletion, credential events) cancels `sending` rows too. If it ran during the SMTP call, a retryable failure wrote the stale copy back as `queued`, and the worker sent it again later to a customer who had unsubscribed or deleted the account. A successful send likewise overwrote the cancellation with `sent` and wrote the recipient address back onto a deleted account's row.
**Root cause:** `_finish` used a full `email.save()` on a copy read before the send, a lost update that ignored any change made to the row meanwhile.
**Changed files:** `services.py` (`_finish`, `deliver`), `tests/test_services.py`
**Fix summary:** `_finish` is a guarded update: `filter(pk=…, status=sending).update(…)`. If the row is no longer `sending`, nothing on it changes (not the status, not `to_email`, not `sent_at`), and `_finish` returns the status the row actually has, which `deliver` now returns at every exit. The `DeliveryAttempt` is still recorded with its true outcome, with `row was cancelled` appended to its detail, because the log answers "did we actually send it?" and a message that reached the relay must show there even if its row ended up cancelled.
**Contract impact:** None to shapes. In the delivery log, a row can now read `cancelled` with a last attempt of `sent` or `retry`; that means the cancel arrived while the message was being sent.
**Tests added/updated:** `test_services.CancelledDuringSendTests.test_a_retryable_failure_does_not_requeue_a_row_cancelled_mid_send`, `test_a_send_that_raced_a_cancel_is_logged_but_the_row_stays_cancelled`. Both verified to fail against the pre-fix code (`QUEUED != CANCELLED`, `SENT != CANCELLED`).
**Notes for future AI:** The guard is on `status` only. A row requeued by `requeue_stuck` and claimed again by a second worker is `sending` again, so a very slow first worker can still overwrite the second one's outcome. Closing that needs a claim token (for example guarding on `claimed_at`), which was deliberately left out of this fix. *(Closed 2026-09-27: `_finish` now guards on `claimed_at`; see the last entry.)*

---

## 2026-09-27 — Announcement fan-out flooded the outbox, and one bad address wedged it

**Endpoint/module:** `services.expand_announcements` (worker fan-out)
**Problem:** Three defects. (1) Every worker cycle queued another 200 recipients per live announcement, however far behind the worker already was: at the default 60 sends a minute the marketing backlog grew without bound. (2) One customer with an address `validate_email` rejects made `queue_email` raise `ValueError`, which rolled back the whole chunk. The cursor never moved, so the same chunk failed every cycle, and with the old single-`try` worker loop (entry above) no other mail was sent either. (3) Each recipient's render read the company profile again (`_base_context` → `get_company`), 200 identical queries per chunk.
**Root cause:** The fan-out had no feedback from delivery, and ran each chunk in one transaction with no per-recipient isolation.
**Changed files:** `constants.py` (`ANNOUNCEMENT_BACKLOG_CHUNKS = 2`), `selectors.py` (`count_queued_marketing`), `exceptions.py` (`UndeliverableAddressError`), `services.py` (`expand_announcements`, `_queue_announcement_chunk`, `_queue_announcement_email`, `_check_address`, `render_email` and `queue_email` gain an optional keyword-only `base_context`), `tests/test_announcements.py`
**Fix summary:** (1) The fan-out stops for this cycle once queued marketing mail (due or waiting for a retry) reaches `ANNOUNCEMENT_BACKLOG_CHUNKS × chunk` (400 by default), and resumes when the worker has sent it down. The count is taken once per call and increased by what the call queues, so several announcements together respect the limit. (2) Each recipient is queued in its own savepoint. `_check_address` now raises `UndeliverableAddressError`, a `ValueError` subclass, so existing callers are unchanged. The fan-out catches only that type, logs the announcement and customer id (never the address), and moves on. The cursor passes the skipped customer, who is not retried. Any other error still fails the chunk and is retried next cycle, so a systemic fault cannot quietly skip a whole audience. (3) `_base_context()` is computed once per chunk and passed through `queue_email(base_context=…)`. Other callers pass nothing and behave as before.
**Contract impact:** No shape change. An announcement's `queued_count` can now end below `audience_size` when a recipient's stored address is not deliverable. A large announcement stays `sending` longer, paced by the send rate.
**Tests added/updated:** `test_announcements.FanOutPacingTests.test_fan_out_pauses_while_the_marketing_backlog_is_full`, `test_a_malformed_address_skips_that_recipient_only`, `test_the_store_profile_is_read_once_per_chunk`. All three verified to fail against the pre-fix code (`1 != 0`, `ValueError: Not a deliverable address`, `2 != 1`). `AnnounceTests.test_the_audience_is_expanded_in_chunks` now sends the queued mail before its last expansion, because with `chunk=1` two queued rows are a full backlog. Its assertions are unchanged.
**Notes for future AI:** The backlog counts marketing rows waiting for a retry too, deliberately: while the relay is failing, the fan-out waits instead of piling more mail onto it.

---

## 2026-09-27 — Security mail queued behind announcement mail and expired unsent

**Endpoint/module:** `services.claim_due`
**Problem:** The worker claimed due rows by `next_attempt_at` alone. During a large announcement, hundreds of marketing rows were due before a login code (10-minute lifetime) or a password reset (30 minutes). At the default 60 sends a minute these were not reached in time, so `deliver` cancelled them as expired and the person never got the email.
**Root cause:** The claim query had no notion of category priority.
**Changed files:** `services.py` (`claim_due`, `_CLAIM_PRIORITY`), `models.py` (index comment only), `tests/test_services.py`
**Fix summary:** `claim_due` orders by `Case(security → 0, transactional → 1, else 2)`, then `next_attempt_at`, keeping `SELECT … FOR UPDATE SKIP LOCKED`. The docstring's "no message is sent twice" was wrong: SKIP LOCKED only stops two workers claiming a row at the same moment, and `requeue_stuck` can hand a slow worker's row to another. It now states at-least-once delivery.
**Contract impact:** None to shapes. Mail order changes: security, then transactional, then marketing.
**Tests added/updated:** `test_services.ClaimPriorityTests.test_security_then_transactional_are_claimed_before_an_older_marketing_backlog`. Verified to fail against the pre-fix code (it claimed the two oldest marketing rows).
**Notes for future AI:** The `idx_email_due (status, next_attempt_at)` index still narrows the scan to queued rows, but the sort on the priority expression happens after that, over every due queued row. That is cheap at the fan-out's backlog limit (about 400 marketing rows plus whatever else is due). If the queue ever holds tens of thousands of due rows, add an index that serves the sort. That needs a migration, which this fix was not allowed to add.

---

## 2026-09-27 — A slow worker could overwrite a re-claimed row; a refused address was repeated in its error

**Endpoint/module:** `services._finish` / `services.deliver` (the email worker), `services._check_address`, `OutboundEmail` indexes (`attach_delivery_counts`, `cancel_announcement`)
**Problem:** (1) Worker A claims a row and its SMTP send stalls past `STUCK_AFTER` (10 minutes). `requeue_stuck` returns the row to `queued` and worker B claims it. When A's send returns, the row is `sending` again, so A's guarded update (status only) applied: A marked B's row `sent`, `failed`, or requeued it, while B was still sending it. (2) `_check_address` raised `UndeliverableAddressError("Not a deliverable address: '<address>'")`; any log or traceback that recorded the exception recorded a customer's address. (3) The announcement delivery counts (every announcement list and detail read) and `cancel_announcement` filtered `OutboundEmail` by `entity_type`/`entity_id` with no index, a scan of the whole 12-month outbox.
**Root cause:** (1) The finish guard identified the claim by status, which a re-claim restores. (2) The message was written for a developer, not for a log that must hold no personal data (§17). (3) No index was added for these queries when announcements shipped.
**Changed files:** `services.py` (`_finish`, `deliver` docstring, `_check_address`), `models.py` (`idx_email_entity`), `migrations/0003_outboundemail_entity_index.py`, `tests/test_services.py`, `docs/DATA_CONTRACT.md`, `docs/SECURITY.md`
**Fix summary:** (1) `_finish` updates only `filter(pk=…, status=sending, claimed_at=<the value deliver loaded>)`. `claim_due` stamps `claimed_at` per claim and `requeue_stuck` clears it, so a re-claim always carries a new value and A's update matches nothing. A's `DeliveryAttempt` is still recorded, with `row was re-claimed` in its detail. (2) The message is now `Not a deliverable email address.` (3) `Index(entity_type, entity_id, status)` named `idx_email_entity`; additive, reversible, not destructive.
**Contract impact:** None to endpoints or shapes. In the delivery log, a row may show an extra attempt noting `row was re-claimed`.
**Tests added/updated:** `test_services.ReclaimedDuringSendTests.test_a_late_success_does_not_mark_the_other_workers_row_sent`, `test_a_late_failure_does_not_requeue_the_other_workers_row` (both failed before the fix: `('sent', …) != ('sending', …)`, `('queued', None) != ('sending', …)`); `QueueTests.test_a_refused_address_is_not_repeated_in_the_error` (failed before: the address was in the message).
**Notes for future AI:** Delivery stays at-least-once: A's message may already have reached the relay when B sends it again. The guard stops A from clobbering B's record, not the duplicate. The claim is identified by the `claimed_at` loaded when `deliver` starts; a row requeued and re-claimed before A even loads it (a batch that takes longer than `STUCK_AFTER` to reach it) is sent by both and either may record the outcome, since both hold the same `claimed_at`; closing that needs the worker to pass its claim time from `claim_due` into `deliver`, which this fix did not do.
