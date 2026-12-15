"""Referrals: only brand-new accounts get linked, a friend counts once and only after a completed order,
every REFERRAL_GOAL counted friends earn exactly one gift, and an unsure sendGift is never repeated."""
import pytest
from django.db import transaction

from apps.gifts.models import Gift
from apps.notifications import telegram
from apps.notifications.models import Notification
from apps.orders.models import Order
from apps.users import referrals
from apps.users.models import ReferralReward, User
from tests.conftest import client_for

pytestmark = pytest.mark.django_db
R = ReferralReward.Status
SECRET = "bot-secret"


@pytest.fixture(autouse=True)
def _secret(settings):
    settings.BOT_API_SECRET = SECRET
    settings.REFERRAL_GOAL = 3


def _start(tid, ref=""):
    from rest_framework.test import APIClient
    data = {"telegram_id": tid, "username": f"u{tid}", "first_name": f"F{tid}"}
    if ref:
        data["ref"] = ref
    return APIClient().post("/api/bot/auth/", data, format="json", HTTP_X_BOT_SECRET=SECRET)


def _complete(u, key):
    o = Order.objects.create(user=u, kind="stars", recipient_username="x", quantity=50, unit_price=200,
                             total_price=10_000, status=Order.Status.COMPLETED, idempotency_key=key)
    with transaction.atomic():
        referrals.on_order_completed(Order.objects.select_related("user").get(pk=o.pk))


@pytest.fixture
def gift(db):
    return Gift.objects.create(name="Heart", price=5000, star_count=15, supplier_ref="5170145012310081615")


@pytest.fixture
def tg(monkeypatch):
    calls = {"balance": 100, "send": True, "sent": []}

    def fake(method, payload):
        if method == "getMyStarBalance":
            return {"amount": calls["balance"]}
        if method == "sendGift":
            calls["sent"].append(payload)
            if isinstance(calls["send"], Exception):
                raise calls["send"]
            return calls["send"]
        return {}
    monkeypatch.setattr(telegram, "call_api", fake)
    return calls


def test_new_user_via_link_is_attached_and_inviter_told(user):
    assert _start(50, f"ref_{user.telegram_id}").status_code == 200
    assert User.objects.get(telegram_id=50).referred_by == user
    n = Notification.objects.get(kind="referral_joined")
    assert n.chat_id == user.telegram_id and "@u50" in n.text and "0/3" in n.text


def test_existing_user_self_and_unknown_refs_are_ignored(user):
    _start(51)
    _start(51, f"ref_{user.telegram_id}")                 # already had an account
    _start(user.telegram_id, f"ref_{user.telegram_id}")    # himself
    _start(52, "ref_777777")                               # no such inviter
    _start(53, "ref_abc")
    assert not User.objects.filter(referred_by__isnull=False).exists()


def test_friend_counts_once_only_after_completed_order(user):
    _start(60, f"ref_{user.telegram_id}")
    f = User.objects.get(telegram_id=60)
    assert referrals.qualified_count(user) == 0
    _complete(f, "a")
    _complete(f, "b")
    assert referrals.qualified_count(user) == 1
    assert Notification.objects.filter(kind="referral_qualified").count() == 1


def test_third_friend_sends_one_gift(user, gift, tg, django_capture_on_commit_callbacks):
    for tid in (70, 71, 72):
        _start(tid, f"ref_{user.telegram_id}")
    with django_capture_on_commit_callbacks(execute=True):
        for i, tid in enumerate((70, 71, 72)):
            _complete(User.objects.get(telegram_id=tid), f"k{i}")
    r = ReferralReward.objects.get()
    assert (r.user, r.number, r.status, r.star_count) == (user, 1, R.SENT, 15)
    assert tg["sent"] == [{"user_id": user.telegram_id, "gift_id": gift.supplier_ref,
                           "text": "RMR STARS: do'stlarni taklif qilganingiz uchun sovg'a!"}]
    assert Notification.objects.filter(kind="referral_reward", chat_id=user.telegram_id).exists()
    assert referrals.deliver(r.pk) == "skipped"  # never twice


def test_not_enough_stars_waits_and_retries_later(user, gift, tg):
    tg["balance"] = 5
    r = ReferralReward.objects.create(user=user, number=1)
    assert referrals.deliver(r.pk) == R.WAITING and tg["sent"] == []
    assert Notification.objects.filter(kind="referral_reward").count() == 1  # admin told once
    tg["balance"] = 100
    ReferralReward.objects.filter(pk=r.pk).update(updated_at=r.created_at.replace(year=2000))
    assert referrals.sweep() == 1
    assert ReferralReward.objects.get(pk=r.pk).status == R.SENT


def test_unknown_outcome_goes_to_admin_and_is_not_retried(user, gift, tg):
    tg["send"] = telegram.TelegramError("timeout", permanent=False)
    r = ReferralReward.objects.create(user=user, number=1)
    assert referrals.deliver(r.pk) == R.MANUAL
    ReferralReward.objects.filter(pk=r.pk).update(updated_at=r.created_at.replace(year=2000))
    assert referrals.sweep() == 0 and len(tg["sent"]) == 1


def test_summary_endpoint(user):
    _start(80, f"ref_{user.telegram_id}")
    d = client_for(user).get("/api/user/referrals/").json()
    assert d["ref_code"] == f"ref_{user.telegram_id}" and d["invited"] == 1 and d["progress"] == 0 and d["goal"] == 3
    assert d["friends"] == [{"name": "@u80", "qualified": False}]


def test_summary_gives_the_full_link_and_survives_telegram_being_down(user, monkeypatch):
    def down(method, payload):
        raise telegram.TelegramError("unreachable")
    monkeypatch.setattr(telegram, "call_api", down)
    assert referrals.summary(user)["link"] == ""
    monkeypatch.setattr(telegram, "call_api", lambda m, p: {"username": "my_bot"})
    assert referrals.summary(user)["link"] == f"https://t.me/my_bot?start=ref_{user.telegram_id}"
