"""Laptop replacement for `celery beat` + worker when Redis is not installed.

Runs the same periodic jobs as CELERY_BEAT_SCHEDULE: re-drive orders stuck in `processing`, deliver/retry
pending Telegram notifications, and check supplier balances. Each job is the same idempotent service function
the Celery tasks call, so running this next to a real Celery worker would be harmless but pointless.
"""
import logging
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.notifications import services as notifications
from apps.payments import services as payments
from apps.orders import costs, services as orders
from apps.gifts import catalog as gifts
from apps.suppliers import callbacks
from apps.users import recipients, referrals

log = logging.getLogger("starly.local_worker")


class Command(BaseCommand):
    help = "Run order/notification sweepers in a loop (laptop mode without Redis/Celery)."

    def add_arguments(self, parser):
        parser.add_argument("--interval", type=int, default=5, help="seconds between sweeps")
        parser.add_argument("--once", action="store_true", help="run one sweep and exit")

    def handle(self, *args, interval, once, **opts):
        last_balance = last_gifts = last_costs = last_avatars = 0.0
        self.stdout.write(f"local worker: sweeping every {interval}s")
        while True:
            close_old_connections()
            for name, job in (("orders", orders.sweep_orders), ("deposits", payments.expire_stale),
                              ("notifications", notifications.sweep), ("referral rewards", referrals.sweep)):
                try:
                    done = job()
                    if done:
                        log.info("%s sweep: %s", name, done)
                except Exception:  # keep the loop alive; the next sweep retries
                    log.exception("%s sweep failed", name)
            if not once and time.monotonic() - last_costs > 60:
                last_costs = time.monotonic()
                try:
                    costs.fill()
                except Exception:
                    log.exception("order costs failed")
            if time.monotonic() - last_balance > 900:
                last_balance = time.monotonic()
                try:
                    callbacks.check_balances()
                except Exception:
                    log.exception("balance check failed")
            # every 10 min, not daily: the size cap must bite before a flood of public lookups fills the disk
            if not once and time.monotonic() - last_avatars > 600:
                last_avatars = time.monotonic()
                try:
                    removed = recipients.prune_avatars()
                    if removed:
                        log.info("avatar cache: removed %s", removed)
                except Exception:
                    log.exception("avatar prune failed")
            if not once and time.monotonic() - last_gifts > 3600:
                last_gifts = time.monotonic()
                try:
                    gifts.sync()
                except Exception:
                    log.warning("gift sync failed", exc_info=True)
            if once:
                return
            time.sleep(interval)
