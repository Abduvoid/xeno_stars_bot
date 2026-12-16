"""Admin dashboard API: permissions, statistics from real rows, user management, ledger-backed adjustments,
supplier management that refuses kinds without a real adapter, and the audit log."""
import pytest

from apps.dashboard.models import AuditLog
from apps.orders.models import Order
from apps.payments.models import Deposit
from apps.suppliers import registry
from apps.suppliers.models import Supplier
from apps.wallet import services as w
from apps.wallet.models import Wallet, WalletTransaction
from tests.conftest import client_for

pytestmark = pytest.mark.django_db
T = WalletTransaction.Type


def _order(user, status, total=19_000, kind="stars", **kw):
    from django.utils import timezone
    o = Order.objects.create(user=user, kind=kind, recipient_username="carol", quantity=100, unit_price=190,
                             total_price=total, status=status, idempotency_key=f"k-{Order.objects.count()}", **kw)
    if status == Order.Status.COMPLETED:
        Order.objects.filter(pk=o.pk).update(completed_at=timezone.now())
    return o


# ------------------------------------------------------------------ permissions
@pytest.mark.parametrize("path", ["/api/admin/stats/", "/api/admin/users/"])
def test_staff_only_reads(path, user, staff):
    assert client_for(user).get(path).status_code == 403
    assert client_for(staff).get(path).status_code == 200


@pytest.mark.parametrize("path", ["/api/admin/suppliers/", "/api/admin/audit-log/"])
def test_superadmin_only_reads(path, staff, superadmin):
    assert client_for(staff).get(path).status_code == 403
    assert client_for(superadmin).get(path).status_code == 200


def test_broadcast_targets_superadmin_only_and_skip_blocked(user, staff, superadmin):
    from apps.users.models import User
    blocked = User.objects.create(username="b", telegram_id=999001, is_blocked=True)
    assert client_for(staff).get("/api/admin/broadcast-targets/").status_code == 403
    ids = client_for(superadmin).get("/api/admin/broadcast-targets/").json()["telegram_ids"]
    assert user.telegram_id in ids and blocked.telegram_id not in ids


def test_staff_cannot_mutate_users(staff, user):
    c = client_for(staff)
    assert c.post(f"/api/admin/users/{user.pk}/block/", {"blocked": True}, format="json").status_code == 403
    assert c.post(f"/api/admin/users/{user.pk}/staff/", {"is_staff": True}, format="json").status_code == 403
    assert c.post(f"/api/admin/users/{user.pk}/adjust/",
                  {"amount": 1000, "reason": "test", "idempotency_key": "abcdefgh"}, format="json").status_code == 403
    assert not WalletTransaction.objects.exists()


def test_anonymous_rejected(client):
    assert client.get("/api/admin/stats/").status_code in (401, 403)


# ------------------------------------------------------------------ statistics
def test_stats_reflect_real_rows(staff, funded, other, card):
    _order(funded, Order.Status.COMPLETED, total=19_000)
    _order(funded, Order.Status.COMPLETED, total=38_000)
    _order(funded, Order.Status.MANUAL_PROCESSING, total=5_000)
    _order(funded, Order.Status.FAILED, total=7_000)
    Deposit.objects.create(user=other, card=card, amount=50_000, status=Deposit.Status.UNDER_REVIEW)
    r = client_for(staff).get("/api/admin/stats/?days=7").json()
    assert r["orders"]["sales"] == 57_000
    assert r["orders"]["completed"] == 2
    assert r["orders"]["held"] == 5_000
    assert r["orders"]["refunded"] == 7_000
    assert r["orders"]["by_status"]["manual_processing"] == 1
    assert r["orders"]["by_kind"]["stars"] == {"count": 2, "sales": 57_000, "profit": 0}  # cost unknown: no profit claimed
    assert r["deposits"]["under_review"] == 1
    assert r["wallets"]["total_balance"] == 1_000_000
    assert len(r["series"]) == 7 and r["series"][-1]["sales"] == 57_000
    assert sum(d["orders"] for d in r["series"]) == 4


@pytest.mark.parametrize("days", ["0", "400", "abc"])
def test_stats_rejects_bad_days(staff, days):
    assert client_for(staff).get(f"/api/admin/stats/?days={days}").status_code == 400


def test_stats_empty_db(staff):
    r = client_for(staff).get("/api/admin/stats/").json()
    assert r["orders"]["sales"] == 0 and len(r["series"]) == 30


# ------------------------------------------------------------------ users
def test_user_list_search_and_aggregates(staff, funded, other):
    _order(funded, Order.Status.COMPLETED, total=19_000)
    c = client_for(staff)
    r = c.get("/api/admin/users/?q=alice").json()
    assert r["count"] == 1
    row = r["results"][0]
    assert row["balance"] == 1_000_000 and row["spent"] == 19_000 and row["orders_count"] == 1
    assert c.get("/api/admin/users/?q=1").json()["count"] >= 1  # telegram id
    assert c.get("/api/admin/users/?role=staff").json()["count"] == 1


def test_user_detail(staff, funded):
    r = client_for(staff).get(f"/api/admin/users/{funded.pk}/").json()
    assert r["telegram_id"] == 1 and len(r["transactions"]) == 1
    assert client_for(staff).get("/api/admin/users/99999/").status_code == 404


def test_block_and_unblock(superadmin, user):
    c = client_for(superadmin)
    r = c.post(f"/api/admin/users/{user.pk}/block/", {"blocked": True, "reason": "fraud"}, format="json")
    assert r.status_code == 200 and r.json()["is_blocked"] is True
    assert client_for(user).get("/api/wallet/").status_code in (401, 403)  # blocked token rejected
    assert AuditLog.objects.filter(action="user.block").count() == 1
    c.post(f"/api/admin/users/{user.pk}/block/", {"blocked": True}, format="json")  # no-op, no extra audit
    assert AuditLog.objects.filter(action="user.block").count() == 1
    assert c.post(f"/api/admin/users/{user.pk}/block/", {"blocked": False}, format="json").json()["is_blocked"] is False


def test_block_requires_strict_bool(superadmin, user):
    r = client_for(superadmin).post(f"/api/admin/users/{user.pk}/block/", {"blocked": "yes"}, format="json")
    assert r.status_code == 400


def test_cannot_block_self_or_superadmin(superadmin, db):
    from apps.users.models import User
    other_super = User.objects.create(username="tg_5", telegram_id=5, is_staff=True, is_superuser=True)
    c = client_for(superadmin)
    assert c.post(f"/api/admin/users/{superadmin.pk}/block/", {"blocked": True}, format="json").status_code == 403
    assert c.post(f"/api/admin/users/{other_super.pk}/staff/", {"is_staff": False}, format="json").status_code == 403


def test_grant_and_revoke_staff(superadmin, user):
    c = client_for(superadmin)
    assert c.post(f"/api/admin/users/{user.pk}/staff/", {"is_staff": True}, format="json").json()["is_staff"]
    assert client_for(user).get("/api/admin/stats/").status_code == 200
    c.post(f"/api/admin/users/{user.pk}/staff/", {"is_staff": False}, format="json")
    assert client_for(user).get("/api/admin/stats/").status_code == 403


# ------------------------------------------------------------------ balance adjustments
def _adjust(c, u, amount, key="adjust-key-1", reason="compensation"):
    return c.post(f"/api/admin/users/{u.pk}/adjust/", {"amount": amount, "reason": reason, "idempotency_key": key},
                  format="json")


def test_adjust_credit_goes_through_ledger(superadmin, user):
    c = client_for(superadmin)
    r = _adjust(c, user, 25_000)
    assert r.status_code == 201
    tx = WalletTransaction.objects.get()
    assert tx.tx_type == T.ADJUSTMENT and tx.amount == 25_000 and tx.balance_after == 25_000
    assert Wallet.objects.get(user=user).balance == 25_000
    assert AuditLog.objects.filter(action="wallet.adjust").count() == 1


def test_adjust_is_idempotent(superadmin, user):
    c = client_for(superadmin)
    assert _adjust(c, user, 25_000).status_code == 201
    r = _adjust(c, user, 25_000)
    assert r.status_code == 200 and r.json()["created"] is False
    assert Wallet.objects.get(user=user).balance == 25_000
    assert _adjust(c, user, 30_000).status_code == 409  # same key, different amount


def test_adjust_debit_cannot_go_negative(superadmin, user):
    c = client_for(superadmin)
    _adjust(c, user, 10_000, key="credit-key-1")
    r = _adjust(c, user, -20_000, key="debit-key-1")
    assert r.status_code == 400 and r.json()["error"]["code"] == "insufficient_funds"
    assert _adjust(c, user, -4_000, key="debit-key-2").status_code == 201
    assert Wallet.objects.get(user=user).balance == 6_000


@pytest.mark.parametrize("amount", [0, 1.5, "100", True, None])
def test_adjust_rejects_bad_amounts(superadmin, user, amount):
    assert _adjust(client_for(superadmin), user, amount).status_code == 400
    assert not WalletTransaction.objects.exists()


def test_adjust_requires_reason_and_key(superadmin, user):
    c = client_for(superadmin)
    assert _adjust(c, user, 100, reason="").status_code == 400
    assert _adjust(c, user, 100, key="short").status_code == 400


# ------------------------------------------------------------------ suppliers
def test_supplier_kinds_without_adapter_are_refused(superadmin):
    c = client_for(superadmin)
    r = c.post("/api/admin/suppliers/", {"name": "X", "slug": "x", "kind": "fragment"}, format="json")
    assert r.status_code == 400 and not Supplier.objects.filter(slug="x").exists()
    assert sorted(c.get("/api/admin/suppliers/").json()["kinds"]) == ["fragment_uz", "manual", "telegram_gift", "tgsuperstars"]


def test_supplier_create_manual_and_disable(superadmin):
    c = client_for(superadmin)
    r = c.post("/api/admin/suppliers/", {"name": "Manual", "slug": "manual-2", "kind": "manual"}, format="json")
    assert r.status_code == 201 and r.json()["adapter_available"] is True
    pk = r.json()["id"]
    assert c.patch(f"/api/admin/suppliers/{pk}/", {"is_active": False}, format="json").json()["is_active"] is False
    assert c.patch(f"/api/admin/suppliers/{pk}/", {"kind": "nope"}, format="json").status_code == 400
    assert c.delete(f"/api/admin/suppliers/{pk}/").status_code == 405
    assert c.get(f"/api/admin/suppliers/{pk}/balance/").json()["supported"] is False


def test_supplier_registered_adapter_balance(superadmin, cb_supplier):
    cb_supplier.balance = 123_000
    c = client_for(superadmin)
    data = c.get("/api/admin/suppliers/").json()
    assert "cbtest" in data["kinds"]
    row = next(s for s in data["results"] if s["slug"] == "cb")
    assert row["adapter_available"] is True
    assert c.get(f"/api/admin/suppliers/{row['id']}/balance/").json() == {"supported": True, "balance": 123_000, "error": ""}
    cb_supplier.balance = TimeoutError()
    assert c.get(f"/api/admin/suppliers/{row['id']}/balance/").json()["error"] == "TimeoutError"


# ------------------------------------------------------------------ orders / deposits lists
def test_admin_order_list_paginates_and_filters(staff, funded):
    for _ in range(3):
        _order(funded, Order.Status.MANUAL_PROCESSING)
    _order(funded, Order.Status.COMPLETED)
    c = client_for(staff)
    r = c.get("/api/admin/orders/?status=manual_processing&limit=2").json()
    assert r["count"] == 3 and len(r["results"]) == 2
    assert r["results"][0]["attempts"] == 0 and r["results"][0]["user_id"] == funded.pk
    assert c.get("/api/admin/orders/?q=alice").json()["count"] == 4
    assert c.get("/api/admin/orders/?kind=gift").json()["count"] == 0
    oid = r["results"][0]["id"]
    assert c.get(f"/api/admin/orders/?q={oid}").json()["count"] == 1


def test_admin_deposit_list_filters(staff, user, other, card):
    Deposit.objects.create(user=user, card=card, amount=50_000, status=Deposit.Status.UNDER_REVIEW)
    Deposit.objects.create(user=other, card=card, amount=60_000)
    c = client_for(staff)
    assert c.get("/api/admin/deposits/").json()["count"] == 2
    assert c.get("/api/admin/deposits/?q=bob").json()["count"] == 1
    assert c.get(f"/api/admin/deposits/?user={user.pk}&status=under_review").json()["count"] == 1


# ------------------------------------------------------------------ gifts / audit
def test_gift_with_orders_cannot_be_deleted(superadmin, funded, gift):
    Order.objects.create(user=funded, kind="gift", gift=gift, recipient_username="carol", unit_price=40_000,
                         total_price=40_000, idempotency_key="g-order-1")
    r = client_for(superadmin).delete(f"/api/admin/gifts/{gift.pk}/")
    assert r.status_code == 409 and r.json()["error"]["code"] == "gift_in_use"


def test_audit_log_lists_actions(superadmin, user):
    c = client_for(superadmin)
    c.post(f"/api/admin/users/{user.pk}/block/", {"blocked": True}, format="json")
    r = c.get("/api/admin/audit-log/?action=user.").json()
    assert r["count"] == 1 and r["results"][0]["action"] == "user.block"
    assert r["results"][0]["actor"] == "999"


def test_profile_exposes_superuser_flag(superadmin):
    assert client_for(superadmin).get("/api/user/profile/").json()["is_superuser"] is True


def test_only_documented_real_adapters_are_registered_in_production_code():
    assert set(registry.ADAPTERS) == {"tgsuperstars", "fragment_uz", "telegram_gift"}


@pytest.mark.parametrize("path", ["/api/public/settings/", "/api/public/theme/"])
def test_app_start_reads_are_not_throttled(path):
    from rest_framework.test import APIClient
    c = APIClient()
    assert {c.get(path).status_code for _ in range(45)} == {200}
