"""Payment request deadline, the "To'lovni tekshirish" claim, and late payments."""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.notifications.models import Notification
from apps.payments import services
from apps.payments.models import Deposit
from apps.wallet.models import Wallet
from conftest import client_for


def balance(u):
    w = Wallet.objects.filter(user=u).first()
    return w.balance if w else 0


def topup(user, card, amount=10_000):
    r = client_for(user).post("/api/wallet/topup/", {"card_id": card.id, "amount": amount}, format="json")
    assert r.status_code == 201, r.data
    return r.data


def age(dep_id, minutes):
    Deposit.objects.filter(public_id=dep_id).update(created_at=timezone.now() - timedelta(minutes=minutes))


def test_response_has_payment_request_fields(user, card, settings):
    settings.DEPOSIT_TTL_MINUTES = 10
    d = topup(user, card)
    assert d["number"] > 0 and d["card_number"] == card.card_number and d["holder_name"] == card.holder_name
    assert d["expires_at"] is not None


def test_detail_and_expiry(user, card, settings):
    settings.DEPOSIT_TTL_MINUTES = 10
    d = topup(user, card)
    c = client_for(user)
    assert c.get(f"/api/wallet/deposits/{d['id']}/").data["status"] == "pending"
    age(d["id"], 11)
    assert c.get(f"/api/wallet/deposits/{d['id']}/").data["status"] == "expired"
    assert Notification.objects.filter(kind="deposit_expired").count() == 1
    assert services.expire_stale() == 0  # already done, not notified twice


def test_sweeper_expires(user, card, settings):
    settings.DEPOSIT_TTL_MINUTES = 10
    fresh, old = topup(user, card), topup(user, card, 20_000)
    age(old["id"], 30)
    assert services.expire_stale() == 1
    assert Deposit.objects.get(public_id=fresh["id"]).status == "pending"
    assert Deposit.objects.get(public_id=old["id"]).status == "expired"


def test_paid_claim_goes_to_admin_and_never_credits(user, card):
    d = topup(user, card)
    c = client_for(user)
    r = c.post(f"/api/wallet/deposits/{d['id']}/paid/")
    assert r.status_code == 200 and r.data["status"] == "under_review"
    assert Notification.objects.filter(kind="deposit_new").count() == 1
    assert c.post(f"/api/wallet/deposits/{d['id']}/paid/").data["status"] == "under_review"  # idempotent
    assert Notification.objects.filter(kind="deposit_new").count() == 1
    assert balance(user) == 0


def test_under_review_does_not_expire(user, card, settings):
    settings.DEPOSIT_TTL_MINUTES = 10
    d = topup(user, card)
    client_for(user).post(f"/api/wallet/deposits/{d['id']}/paid/")
    age(d["id"], 60)
    assert services.expire_stale() == 0


def test_paid_after_deadline_refused(user, card, settings):
    settings.DEPOSIT_TTL_MINUTES = 10
    d = topup(user, card)
    age(d["id"], 11)
    r = client_for(user).post(f"/api/wallet/deposits/{d['id']}/paid/")
    assert r.status_code == 409 and r.data["error"]["code"] == "deposit_expired"


def test_admin_can_approve_late_payment(user, staff, card, settings):
    settings.DEPOSIT_TTL_MINUTES = 10
    d = topup(user, card)
    age(d["id"], 11)
    services.expire_stale()
    assert client_for(staff).post(f"/api/admin/deposits/{d['id']}/approve/").status_code == 200
    assert balance(user) == 10_000


def test_other_user_cannot_see_or_claim(user, other, card):
    d = topup(user, card)
    assert client_for(other).get(f"/api/wallet/deposits/{d['id']}/").status_code == 404
    assert client_for(other).post(f"/api/wallet/deposits/{d['id']}/paid/").status_code == 404


@pytest.fixture
def auto(settings):
    settings.SMS_WEBHOOK_SECRET = "s3cret-token-123"
    settings.SMS_SENDERS = ["kapitalbank"]
    settings.DEPOSIT_TTL_MINUTES = 10
    return settings


def test_late_sms_still_credits_expired_deposit(auto, user, card):
    from rest_framework.test import APIClient
    d = topup(user, card)
    age(d["id"], 15)
    services.expire_stale()
    n = f"{d['amount']:,}".replace(",", " ")
    r = APIClient().post("/api/payments/sms/s3cret-token-123/",
                         {"from": "Kapitalbank", "text": f"Popolnenie {n}.00 UZS karta *1234"}, format="json")
    assert r.data["status"] == "matched" and balance(user) == d["amount"]


def test_bot_payment_text():
    from bot.services import texts
    d = {"number": 43, "amount": 10_037, "card_number": "5614682203285939", "holder_name": "A <B>", "bank_name": "Kapitalbank",
         "created_at": "2026-12-09T06:49:36Z", "expires_at": "2026-12-09T06:59:36Z", "auto_confirm": True}
    t = texts.payment_text(d)
    assert "11:49:36 — 11:59:36 (Toshkent)" in t and "Aniq 10 daqiqa" in t
    assert "<code>5614 6822 0328 5939</code>" in t and "A &lt;B&gt;" in t and "10 037 so'm" in t
