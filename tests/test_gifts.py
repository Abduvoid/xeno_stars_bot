import pytest

from apps.dashboard import store
from apps.gifts import catalog
from apps.gifts.models import Gift
from apps.notifications import telegram
from apps.orders import services as orders
from apps.orders.models import Order
from apps.users.models import User
from apps.wallet import services as wallet
from apps.wallet.models import WalletTransaction
from conftest import client_for

LISTED = [{"id": "g1", "star_count": 15, "sticker": {"emoji": "x", "thumbnail": {"file_id": "f1"}}},
          {"id": "g2", "star_count": 50, "sticker": {"emoji": "y"}},
          {"id": "gone", "star_count": 25, "remaining_count": 0, "sticker": {}}]


class Tg:
    """Stands in for the Bot API."""

    def __init__(self, balance=100, username="alice", send=True):
        self.balance, self.username, self.send, self.sent = balance, username, send, []

    def __call__(self, method, payload):
        if method == "getAvailableGifts":
            return {"gifts": LISTED}
        if method == "getChat":
            return {"username": self.username, "type": "private"}
        if method == "getMyStarBalance":
            return {"amount": self.balance}
        assert method == "sendGift"
        self.sent.append(payload)
        if isinstance(self.send, Exception):
            raise self.send
        return self.send


@pytest.fixture
def tg(db, monkeypatch):
    fake = Tg()
    monkeypatch.setattr(telegram, "call_api", fake)
    store.set_int("stars_unit_price", 200)
    store.set_int("gift_markup_percent", 10)
    catalog.sync()
    return fake


def buy(user, to="alice", key="giftkey-1"):
    wallet.credit(user, 100_000, WalletTransaction.Type.DEPOSIT, key=f"seed:{key}")
    o, _ = orders.create_order(user, "gift", to, key, gift_id=Gift.objects.get(supplier_ref="g1").pk)
    orders.process_order(o.pk)
    o.refresh_from_db()
    return o


def test_sync_and_prices(tg, user):
    assert list(Gift.objects.values_list("supplier_ref", flat=True)) == ["g1", "g2"]
    data = client_for(user).get("/api/gifts/").json()["gifts"]
    assert [g["price"] for g in data] == [3300, 11000]
    assert data[0]["image_url"] == f"/api/public/gift/{data[0]['id']}/image/"
    store.set_int("stars_unit_price", 300)
    assert catalog.price_of(Gift.objects.get(supplier_ref="g1")) == 4950
    assert catalog.sync()["created"] == 0


def test_typed_price_wins_and_sync_keeps_it(tg, superadmin):
    g = Gift.objects.get(supplier_ref="g1")
    r = client_for(superadmin).patch(f"/api/admin/gifts/{g.pk}/", {"price": 9999}, format="json")
    assert r.status_code == 200 and r.json()["price"] == 9999
    catalog.sync()
    assert catalog.price_of(Gift.objects.get(pk=g.pk)) == 9999


def test_sent_once_and_completed(tg, user):
    o = buy(user)
    assert o.status == Order.Status.COMPLETED and o.total_price == 3300
    assert tg.sent == [{"user_id": user.telegram_id, "gift_id": "g1"}]
    orders.process_order(o.pk)
    assert len(tg.sent) == 1


@pytest.mark.parametrize("setup", [{"balance": 3}, {"username": "someone_else"}])
def test_not_sendable_goes_to_admin_and_can_be_retried(tg, user, superadmin, setup):
    for k, v in setup.items():
        setattr(tg, k, v)
    o = buy(user)
    assert o.status == Order.Status.MANUAL_PROCESSING and tg.sent == []
    tg.balance, tg.username = 100, "alice"
    orders.requeue(superadmin, o.pk)
    orders.process_order(o.pk)
    o.refresh_from_db()
    assert o.status == Order.Status.COMPLETED and len(tg.sent) == 1


def test_unknown_outcome_is_never_resent(tg, user, superadmin):
    tg.send = telegram.TelegramError("telegram unreachable")
    o = buy(user)
    assert o.status == Order.Status.MANUAL_PROCESSING
    orders.requeue(superadmin, o.pk)
    orders.process_order(o.pk)
    o.refresh_from_db()
    assert o.status == Order.Status.MANUAL_PROCESSING and len(tg.sent) == 1


def test_unknown_recipient_is_manual(tg, user):
    o = buy(user, to="stranger")
    assert o.status == Order.Status.MANUAL_PROCESSING and tg.sent == []
