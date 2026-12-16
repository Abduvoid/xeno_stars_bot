"""Manual delivery with a screenshot and the customer's review: checked by content, stored privately, posted to the channel."""
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.notifications import telegram
from apps.notifications.models import Notification
from apps.notifications.services import deliver
from apps.orders.models import Order
from tests.conftest import client_for

pytestmark = pytest.mark.django_db
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100


@pytest.fixture(autouse=True)
def _env(settings, tmp_path):
    settings.MEDIA_ROOT, settings.ORDER_CHANNEL_ID, settings.ADMIN_TELEGRAM_ID = tmp_path, "-100555", "999"


@pytest.fixture
def order(user):
    return Order.objects.create(user=user, kind="premium", months=1, recipient_username="carolina", unit_price=43_000,
                                total_price=43_000, status="manual_processing", idempotency_key="premium-1")


def img(data=PNG, name="s.png"):
    return SimpleUploadedFile(name, data, content_type="image/png")


def post(who, o, action, **data):
    return client_for(who).post(f"/api/admin/orders/{o.public_id}/{action}/", data, format="multipart")


def channel():
    return Notification.objects.filter(kind="channel_order").order_by("id")


def test_complete_with_photo_and_review_goes_to_the_channel(order, staff, monkeypatch):
    r = post(staff, order, "complete", reference="sent 16:40", photo=img(), review="Tez <b>keldi</b>!")
    assert r.status_code == 200 and r.json()["has_proof"] and r.json()["status"] == "completed"
    n = channel().get()
    assert "Tez &lt;b&gt;keldi&lt;/b&gt;!" in n.text and "carolina" not in n.text and "sent 16:40" not in n.text
    assert "necha soniyada" not in n.text  # a manual order was not delivered in seconds
    calls = []
    monkeypatch.setattr(telegram, "call_api", lambda m, p, f=None: calls.append((m, p, f)) or {})
    assert deliver(n.pk) == "sent"
    method, payload, files = calls[0]
    assert method == "sendPhoto" and payload["chat_id"] == -100555 and files["photo"][1] == PNG


def test_photo_is_optional_and_json_still_works(order, staff):
    r = client_for(staff).post(f"/api/admin/orders/{order.public_id}/complete/", {"reference": "x"}, format="json")
    assert r.status_code == 200 and channel().get().photo == ""


@pytest.mark.parametrize("data,code", [(b"<html>not an image", "bad_image"), (b"%PDF-1.4 aaaaaaaaaaa", "bad_image")])
def test_bad_image_changes_nothing(order, staff, data, code):
    r = post(staff, order, "complete", reference="x", photo=img(data))
    order.refresh_from_db()
    assert r.status_code == 400 and r.json()["error"]["code"] == code
    assert order.status == "manual_processing" and not channel().exists()


def test_review_after_delivery(order, staff, user):
    assert post(staff, order, "proof", review="Rahmat").status_code in (400, 409)  # not delivered yet
    post(staff, order, "complete", reference="x")
    assert post(staff, order, "proof").json()["error"]["code"] == "proof_required"
    assert post(staff, order, "proof", review="a" * 501).json()["error"]["code"] == "review_too_long"
    assert post(user, order, "proof", review="Rahmat").status_code == 403
    assert post(staff, order, "proof", review="Rahmat").status_code == 200
    assert "Rahmat" in channel().last().text and channel().count() == 2


def test_longest_caption_fits_telegram(order, staff):
    import re
    post(staff, order, "complete", reference="x", photo=img(), review="w" * 500)
    assert len(re.sub(r"<[^>]+>", "", channel().get().text)) <= 1024


def test_missing_file_sends_text_and_failure_reaches_the_admin(order, staff, monkeypatch, settings):
    post(staff, order, "complete", reference="x", photo=img())
    n = channel().get()
    (Path(settings.MEDIA_ROOT) / n.photo).unlink()

    def refuse(method, payload, files=None):
        assert method == "sendMessage"
        raise telegram.TelegramError("403: bot is not a member", permanent=True)
    monkeypatch.setattr(telegram, "call_api", refuse)
    assert deliver(n.pk) == "failed"
    assert Notification.objects.filter(kind="channel_failed", chat_id=999).count() == 1
