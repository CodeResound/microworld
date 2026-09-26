"""Send queued email: the notifications outbox worker (ROADMAP.md §17).

Run it as a long-lived service next to gunicorn (see deploy/). It resolves
pending recovery requests, requeues rows abandoned by a crashed worker, then
claims due messages and sends them through SMTP, retrying failures with
backoff. Several copies may run at once: rows are claimed with SKIP LOCKED.

Background-task spec (§15):
- Name: run_email_worker (a management command, not a queue consumer library).
- Input: OutboundEmail rows with status=queued and next_attempt_at due, pending
  RecoveryRequest rows, and live announcements (one recipient chunk each per
  cycle, turned into marketing outbox rows).
- Output / side effects: an SMTP send, one DeliveryAttempt per try, the status
  moving to sent / failed / cancelled or back to queued with a later
  next_attempt_at.
- Retry: 1 min, 5 min, 30 min, 2 h, 6 h, then failed. Security mail is never
  retried (the person asks again).
- Failure: a failed message rests in the delivery log; the loop never dies on
  one message.
- Idempotency: every row has a unique idempotency key. A crash after the SMTP
  send but before the status update can resend that one message after the
  10-minute stuck window; that is accepted (at-least-once delivery).
- Timeout: EMAIL_TIMEOUT per SMTP connection; the loop sleeps between empty
  polls.
- Related app: notifications.
"""

from __future__ import annotations

import signal
import time
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections, connection

from notifications import services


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
        per_minute = max(1, settings.EMAIL_SEND_RATE_PER_MINUTE)
        sent_times: list[float] = []
        while not self._stopping:
            if not connection.in_atomic_block:  # never true in the real worker; tests run inside one
                close_old_connections()
            try:
                services.resolve_recovery_requests()
                services.expand_announcements()
                services.requeue_stuck()
                now = time.monotonic()
                sent_times = [t for t in sent_times if now - t < 60]
                budget = min(options["batch"], per_minute - len(sent_times))
                ids = services.claim_due(budget) if budget > 0 else []
                for email_id in ids:
                    if self._stopping:
                        break
                    services.deliver(email_id)
                    sent_times.append(time.monotonic())
            except Exception as exc:  # noqa: BLE001 — the loop must survive; details go to the log
                self.stderr.write(self.style.ERROR(f"worker cycle failed: {type(exc).__name__}"))
                ids = []
            if options["once"]:
                return
            if not ids:
                time.sleep(options["idle_sleep"])
        self.stdout.write("Email worker stopped.")

    def _stop(self, *_: Any) -> None:
        self._stopping = True
