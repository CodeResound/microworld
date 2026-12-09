"""Send queued email: the notifications outbox worker (ROADMAP.md §17).

Run it as a long-lived service next to gunicorn (see deploy/). Each cycle it
resolves pending recovery requests, expands live announcements, requeues rows
abandoned by a crashed worker, then claims due messages (security first, then
transactional, then marketing) and sends them through SMTP, retrying failures
with backoff. Several copies may run at once: rows are claimed with SKIP LOCKED.

Background-task spec (§15):
- Name: run_email_worker (a management command, not a queue consumer library).
- Input: OutboundEmail rows with status=queued and next_attempt_at due, pending
  RecoveryRequest rows, and live announcements (one recipient chunk each per
  cycle, turned into marketing outbox rows; paused while two chunks of
  marketing mail are already queued).
- Output / side effects: an SMTP send, one DeliveryAttempt per try, the status
  moving to sent / failed / cancelled or back to queued with a later
  next_attempt_at.
- Retry: 1 min, 5 min, 30 min, 2 h, 6 h, then failed. Security mail is never
  retried (the person asks again).
- Failure: a failed message rests in the delivery log; the loop never dies on
  one message. Each step of a cycle is isolated: an error in recovery
  resolution, announcement fan-out or the stuck-row requeue is logged with its
  traceback and the cycle still claims and sends mail. On SIGTERM or SIGINT the
  current message finishes, and rows claimed but not yet sent go straight back
  to the queue instead of waiting out the stuck window.
- Idempotency: every row has a unique idempotency key. A crash after the SMTP
  send but before the status update can resend that one message after the
  10-minute stuck window; that is accepted (at-least-once delivery).
- Timeout: EMAIL_TIMEOUT per SMTP connection; the loop sleeps between empty
  polls.
- Delivery off: with no EMAIL_HOST (EMAIL_DELIVERY_ENABLED false) the worker
  still resolves recovery requests and expands announcements, but claims and
  sends nothing; every message stays queued until SMTP is configured.
- Related app: notifications.
"""

from __future__ import annotations

import logging
import signal
import time
from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections, connection

from notifications import services

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "Send queued outbound email. Runs until stopped (SIGTERM or SIGINT). "
        "Use --once to process what is due now and exit, for cron or tests."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--once", action="store_true", help="Process due work once, then exit.")
        parser.add_argument("--batch", type=int, default=20, help="Messages claimed per cycle (default 20).")
        parser.add_argument("--idle-sleep", type=float, default=5.0, help="Seconds to wait when nothing is due.")

    def handle(self, *args: Any, **options: Any) -> None:
        self._stopping = False
        if not options["once"]:
            signal.signal(signal.SIGTERM, self._stop)
            signal.signal(signal.SIGINT, self._stop)
        if not settings.EMAIL_DELIVERY_ENABLED:
            logger.warning("Email delivery is off (EMAIL_HOST is not set): messages stay queued and none is sent.")
        per_minute = max(1, settings.EMAIL_SEND_RATE_PER_MINUTE)
        sent_times: list[float] = []
        while not self._stopping:
            if not connection.in_atomic_block:  # never true in the real worker; tests run inside one
                close_old_connections()
            # Each step is isolated so a failure in one never keeps mail, least
            # of all security mail, from being claimed and sent.
            self._step("resolve_recovery_requests", services.resolve_recovery_requests)
            self._step("expand_announcements", services.expand_announcements)
            self._step("requeue_stuck", services.requeue_stuck)
            now = time.monotonic()
            sent_times = [t for t in sent_times if now - t < 60]
            budget = min(options["batch"], per_minute - len(sent_times))
            ids = self._step("claim_due", services.claim_due, budget) if budget > 0 else None
            ids = ids or []
            self._deliver(ids, sent_times)
            if options["once"]:
                return
            if not ids:
                time.sleep(options["idle_sleep"])
        self.stdout.write("Email worker stopped.")

    def _step(self, name: str, func: Callable[..., Any], *args: Any) -> Any:
        """Run one step of the cycle; log a failure with its traceback and carry on."""
        try:
            return func(*args)
        except Exception:  # noqa: BLE001 — the loop must survive; details go to the log
            logger.exception("notifications: worker step %s failed", name)
            self.stderr.write(self.style.ERROR(f"worker step {name} failed; see the log"))
            return None

    def _deliver(self, ids: list[Any], sent_times: list[float]) -> None:
        """Send the claimed rows in order; on a stop, release the ones not reached."""
        done = 0
        try:
            for email_id in ids:
                if self._stopping:
                    break
                self._step("deliver", services.deliver, email_id)
                done += 1
                sent_times.append(time.monotonic())
        finally:
            if done < len(ids):
                self._step("release_claims", services.release_claims, ids[done:])

    def _stop(self, *_: Any) -> None:
        self._stopping = True
