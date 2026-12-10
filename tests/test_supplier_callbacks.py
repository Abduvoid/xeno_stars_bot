import json
import pytest
from rest_framework.test import APIClient
from apps.notifications.models import Notification
from apps.orders import services as osvc
from apps.suppliers import callbacks
from apps.wallet.models import Wallet, WalletTransaction
from conftest import sign


def bal(u): return Wallet.objects.get(user=u).balance


def post(order, status, order_id="EXT-1", sig=None, slug="cb", body=None):
    raw = body if body is not None else json.dumps({"request_id": str(order.public_id), "status": status, "order_id": order_id}).encode()
    return APIClient().post(f"/api/suppliers/{slug}/callback/", raw, content_type="application/json",
                            HTTP_X_TEST_SIG=sig if sig is not None else sign(raw))


@pytest.fixture
def pending_order(funded, cb_supplier):
    o, _ = osvc.create_order(funded, "stars", "bob_user", "cb-key-00001", quantity=100)
    assert osvc.process_order(o.pk) == "pending"  # real registry path -> adapter.submit -> pending
    o.refresh_from_db()
    assert o.status == "processing"
    return o


def test_verified_delivered_callback_completes_once(pending_order, funded):
    r = post(pending_order, "delivered")
    assert r.status_code == 200 and r.json()["result"] == "completed"
    pending_order.refresh_from_db()
    assert pending_order.status == "completed" and pending_order.external_id == "EXT-1"
    assert post(pending_order, "delivered").status_code == 200  # supplier retry / replay
    assert Notification.objects.filter(kind="order_completed").count() == 1


def test_bad_or_missing_signature_changes_nothing(pending_order, funded):
    assert post(pending_order, "delivered", sig="deadbeef").status_code == 403
    assert post(pending_order, "delivered", sig="").status_code == 403
    pending_order.refresh_from_db()
    assert pending_order.status == "processing" and bal(funded) == 1_000_000 - 19_000


def test_tampered_body_rejected(pending_order):
    good = json.dumps({"request_id": str(pending_order.public_id), "status": "failed"}).encode()
    forged = json.dumps({"request_id": str(pending_order.public_id), "status": "delivered", "order_id": "X"}).encode()
    assert post(pending_order, "x", sig=sign(good), body=forged).status_code == 403


def test_failed_callback_refunds_exactly_once(pending_order, funded):
    assert post(pending_order, "failed").status_code == 200
    assert post(pending_order, "failed").status_code == 200
    pending_order.refresh_from_db()
    assert pending_order.status == "failed" and bal(funded) == 1_000_000
    assert WalletTransaction.objects.filter(tx_type="refund").count() == 1


def test_conflicting_late_callbacks_never_change_a_final_order(pending_order, funded):
    post(pending_order, "delivered")
    post(pending_order, "failed")  # contradictory: must not refund a delivered order
    pending_order.refresh_from_db()
    assert pending_order.status == "completed" and bal(funded) == 1_000_000 - 19_000
    assert not WalletTransaction.objects.filter(tx_type="refund").exists()


def test_pending_callback_keeps_processing(pending_order):
    assert post(pending_order, "pending").status_code == 200
    pending_order.refresh_from_db()
    assert pending_order.status == "processing"


def test_delivered_for_manual_order_alerts_admin_and_does_not_complete_or_refund(pending_order, funded):
    from apps.orders.models import Order
    Order.objects.filter(pk=pending_order.pk).update(status="manual_processing")
    assert post(pending_order, "delivered").json()["result"] == "needs_review"
    pending_order.refresh_from_db()
    assert pending_order.status == "manual_processing"
    assert Notification.objects.filter(kind="order_alert", chat_id=999).exists()


def test_unknown_supplier_unknown_request_and_malformed(pending_order, cb_supplier):
    assert post(pending_order, "delivered", slug="nope").status_code == 404
    assert post(pending_order, "delivered", slug="manual").status_code == 404
    ghost = type("O", (), {"public_id": "00000000-0000-0000-0000-000000000000"})()
    assert post(ghost, "delivered").status_code == 404
    junk = b"not json"
    assert post(pending_order, "x", body=junk, sig=sign(junk)).status_code == 400
    assert APIClient().get("/api/suppliers/cb/callback/").status_code == 405


def test_callback_needs_no_user_auth_but_other_suppliers_cannot_hit_this_order(pending_order, db):
    from apps.suppliers.models import Supplier
    Supplier.objects.create(name="Other", slug="other", kind="cbtest", priority=2)
    assert post(pending_order, "delivered", slug="other").status_code == 404  # request belongs to supplier "cb"


# ---- balance alerts
def test_low_balance_alert_once_and_not_when_fine(cb_supplier, superadmin):
    from django.core.cache import cache
    from conftest import client_for
    cache.clear()
    assert callbacks.check_balances() == []  # threshold unset => silent
    client_for(superadmin).put("/api/admin/settings/", {"supplier_low_balance": 100_000}, format="json")
    cb_supplier.balance = 500_000
    assert callbacks.check_balances() == []
    cb_supplier.balance = 50_000
    assert callbacks.check_balances() == ["cb"] and callbacks.check_balances() == []  # deduplicated
    assert Notification.objects.filter(kind="supplier_balance").count() == 1


def test_balance_errors_and_unsupported_balance_do_not_crash(cb_supplier, superadmin):
    from django.core.cache import cache
    from conftest import client_for
    cache.clear()
    client_for(superadmin).put("/api/admin/settings/", {"supplier_low_balance": 100_000}, format="json")
    cb_supplier.balance = RuntimeError("boom")
    assert callbacks.check_balances() == []
    cb_supplier.balance = None
    assert callbacks.check_balances() == []
