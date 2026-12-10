"""Laptop mode: `run_local_worker` must do what celery beat does (re-drive stuck orders, deliver notifications)."""
import pytest
from django.core.management import call_command

from apps.notifications.models import Notification
from apps.orders.models import Order

pytestmark = pytest.mark.django_db


def test_one_sweep_moves_stuck_order_and_sends_notification(funded):
    o = Order.objects.create(user=funded, kind="stars", recipient_username="carol", quantity=100, unit_price=190,
                             total_price=19_000, idempotency_key="stuck-order-1")
    n = Notification.objects.create(chat_id=1, user=funded, kind="test", text="salom")
    call_command("run_local_worker", "--once")
    o.refresh_from_db(); n.refresh_from_db()
    assert o.status == Order.Status.MANUAL_PROCESSING  # no supplier adapter: never "completed"
    assert n.status == Notification.Status.SENT


def test_eager_mode_is_off_in_tests():
    from django.conf import settings
    assert settings.CELERY_TASK_ALWAYS_EAGER is False
