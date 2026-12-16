import logging
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import messages, telegram
from .models import Notification

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 8
CLAIM = timedelta(minutes=2)  # if the sender dies mid-way, the message is retried after this


def _create(chat_id, kind, text, user=None, photo=""):
    n = Notification.objects.create(chat_id=chat_id, user=user, kind=kind, text=text[:4000], photo=photo)
    transaction.on_commit(lambda: _kick(n.id))
    return n


def _kick(notification_id):
    try:
        from .tasks import deliver_notification_task
        deliver_notification_task.delay(notification_id)
    except Exception:  # broker down: the sweeper picks it up
        log.warning("could not enqueue notification %s; sweeper will retry", notification_id)


def notify_user(user, kind, text):
    if user.telegram_id:
        return _create(user.telegram_id, kind, text, user)


def notify_admin(kind, text):
    if settings.ADMIN_TELEGRAM_ID:
        return _create(int(settings.ADMIN_TELEGRAM_ID), kind, text)


def notify_channel(kind, text, photo=""):
    """Public proof post in the orders channel (ORDER_CHANNEL_ID, numeric -100… id). The bot must be a channel admin."""
    cid = str(settings.ORDER_CHANNEL_ID or "").strip()
    if cid.lstrip("-").isdigit():
        return _create(int(cid), kind, text, photo=photo)


def deliver(notification_id) -> str:
    # Claim the row with one conditional UPDATE before sending. The web process and the worker can both pick up the
    # same message, and SQLite ignores select_for_update, so a plain "read, send, save" sent it twice.
    now = timezone.now()
    pending = Notification.objects.filter(pk=notification_id, status=Notification.Status.PENDING)
    if not pending.exclude(next_attempt_at__gt=now).update(next_attempt_at=now + CLAIM):
        return "not_due" if pending.exists() else "skipped"
    n = Notification.objects.get(pk=notification_id)
    try:
        photo = Path(settings.MEDIA_ROOT) / n.photo if n.photo else None
        if photo and photo.is_file():
            telegram.send_photo(n.chat_id, photo, n.text)
        else:
            telegram.send_message(n.chat_id, n.text)
    except telegram.TelegramError as e:
        n.attempts += 1
        n.last_error = str(e)[:255]
        if e.permanent or n.attempts >= MAX_ATTEMPTS:
            n.status = Notification.Status.FAILED
            if n.kind == "channel_order":  # otherwise nobody notices that the channel went quiet
                notify_admin("channel_failed", messages.admin_channel_failed(n.last_error))
        else:
            n.next_attempt_at = timezone.now() + timedelta(seconds=e.retry_after or min(30 * 2 ** n.attempts, 3600))
        n.save()
        return n.status
    n.status, n.sent_at = Notification.Status.SENT, timezone.now()
    n.save()
    return "sent"


def sweep():
    due = Notification.objects.filter(status=Notification.Status.PENDING).exclude(next_attempt_at__gt=timezone.now())
    return [deliver(pk) for pk in list(due.values_list("pk", flat=True)[:100])]
