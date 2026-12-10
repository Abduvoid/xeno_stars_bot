import threading
import pytest
from apps.notifications.models import Notification
from apps.orders import services as osvc
from apps.orders.models import Order
from apps.suppliers.base import SupplierPermanentError, SupplierResult, SupplierTemporaryError
from apps.suppliers.models import SupplierTransaction
from apps.wallet.errors import IdempotencyConflict, InsufficientFunds, InvalidAmount, InvalidState, ServiceError
from apps.wallet.models import Wallet, WalletTransaction
from conftest import FakeSupplier, client_for

D = SupplierResult("delivered", "SUP-1", raw={"status": "delivered"})


def bal(u): return Wallet.objects.get(user=u).balance
def stars(u, qty=100, key="key-00000001", name="bob_user"): return osvc.create_order(u, "stars", name, key, quantity=qty)


# ---- creation / funds
def test_stars_order_debits_exact_total_and_snapshots_price(funded):
    o, created = stars(funded, 100)
    assert created and o.total_price == 100 * 190 and o.unit_price == 190 and o.status == "processing"
    assert bal(funded) == 1_000_000 - 19_000
    assert WalletTransaction.objects.filter(tx_type="purchase", amount=-19_000).count() == 1


def test_price_change_does_not_affect_existing_order(funded, superadmin):
    o, _ = stars(funded, 100)
    client_for(superadmin).put("/api/admin/settings/", {"stars_unit_price": 500}, format="json")
    assert Order.objects.get(pk=o.pk).total_price == 19_000
    o2, _ = stars(funded, 100, key="key-00000002")
    assert o2.total_price == 50_000


def test_duplicate_request_same_key_charges_once(funded):
    o1, c1 = stars(funded, key="same-key-1")
    o2, c2 = stars(funded, key="same-key-1")
    assert (c1, c2) == (True, False) and o1.pk == o2.pk
    assert Order.objects.count() == 1 and bal(funded) == 1_000_000 - 19_000


def test_same_key_different_params_conflicts(funded):
    stars(funded, 100, key="same-key-1")
    with pytest.raises(IdempotencyConflict):
        stars(funded, 200, key="same-key-1")
    with pytest.raises(IdempotencyConflict):
        stars(funded, 100, key="same-key-1", name="other_person")
    assert bal(funded) == 1_000_000 - 19_000


def test_insufficient_balance_creates_no_order(user):
    from apps.wallet import services as w
    w.credit(user, 1000, WalletTransaction.Type.DEPOSIT, "s")
    with pytest.raises(InsufficientFunds):
        stars(user, 100)
    assert Order.objects.count() == 0 and bal(user) == 1000


@pytest.mark.parametrize("qty", [0, -5, 49, 10_001, 1.5, "100", True, None])
def test_invalid_quantity_rejected(funded, qty):
    with pytest.raises(ServiceError):
        osvc.create_order(funded, "stars", "bob_user", "key-00000009", quantity=qty)
    assert Order.objects.count() == 0 and bal(funded) == 1_000_000


@pytest.mark.parametrize("name", ["", "ab", "1abcdef", "a b c d e", "x" * 40, "bad-name!", "@"])
def test_invalid_username_rejected(funded, name):
    with pytest.raises(ServiceError):
        osvc.create_order(funded, "stars", name, "key-00000009", quantity=100)


def test_unverified_recipient_requires_confirmation(funded, monkeypatch):
    from apps.notifications import telegram
    monkeypatch.setattr(telegram, "call_api", lambda m, p: (_ for _ in ()).throw(telegram.TelegramError("400: chat not found", permanent=True)))
    with pytest.raises(ServiceError) as e:
        osvc.create_order(funded, "stars", "bob_user", "key-00000009", quantity=100)
    assert e.value.code == "recipient_unconfirmed" and Order.objects.count() == 0
    o, _ = osvc.create_order(funded, "stars", "bob_user", "key-00000009", quantity=100, confirm_unverified=True)
    assert o.recipient_verified is False


def test_channel_username_is_invalid_recipient(funded, monkeypatch):
    from apps.notifications import telegram
    monkeypatch.setattr(telegram, "call_api", lambda m, p: {"type": "channel"})
    with pytest.raises(ServiceError) as e:
        stars(funded)
    assert e.value.code == "invalid_recipient"


def test_gift_order(funded, gift):
    o, _ = osvc.create_order(funded, "gift", "bob_user", "key-00000003", gift_id=gift.id)
    assert o.total_price == 40_000 and o.gift_id == gift.id and bal(funded) == 960_000
    gift.is_available = False; gift.save()
    with pytest.raises(ServiceError) as e:
        osvc.create_order(funded, "gift", "bob_user", "key-00000004", gift_id=gift.id)
    assert e.value.code == "gift_unavailable"
    with pytest.raises(ServiceError):
        osvc.create_order(funded, "gift", "bob_user", "key-00000005", gift_id=99999)


# ---- processing / verification
def test_manual_fallback_never_completes(funded):
    o, _ = stars(funded)
    assert osvc.process_order(o.pk) == "manual"  # default registry: no HTTP supplier configured
    o.refresh_from_db()
    assert o.status == "manual_processing" and o.completed_at is None and bal(funded) == 1_000_000 - 19_000


def test_verified_delivery_completes(funded, use_supplier, settings):
    settings.ORDER_CHANNEL_ID = "-1001234567890"
    use_supplier(FakeSupplier(submit=[D]))
    o, _ = stars(funded)
    assert osvc.process_order(o.pk) == "completed"
    o.refresh_from_db()
    assert (o.status, o.external_id) == ("completed", "SUP-1") and o.completed_at
    assert SupplierTransaction.objects.get(order=o).status == "delivered"
    # the customer watches the bot's order message; the report goes to the admin and the proof post to the channel
    assert not Notification.objects.filter(chat_id=funded.telegram_id, kind="order_completed").exists()
    assert Notification.objects.filter(kind="order_completed", chat_id=999).count() == 1
    post = Notification.objects.get(kind="channel_order")
    assert post.chat_id == -1001234567890 and "Muvaffaqiyatli" in post.text and "alice" not in post.text  # public channel: masked


def test_no_channel_post_without_a_channel(funded, use_supplier, settings):
    settings.ORDER_CHANNEL_ID = ""
    use_supplier(FakeSupplier(submit=[D]))
    o, _ = stars(funded)
    assert osvc.process_order(o.pk) == "completed"
    assert not Notification.objects.filter(kind="channel_order").exists()


def test_delivered_without_external_id_is_not_accepted(funded, use_supplier):
    use_supplier(FakeSupplier(submit=[SupplierResult("delivered", "")]))
    o, _ = stars(funded)
    osvc.process_order(o.pk)
    o.refresh_from_db()
    assert o.status == "processing"  # never completed on an unverifiable response


def test_pending_supplier_does_not_complete(funded, use_supplier):
    use_supplier(FakeSupplier(submit=[SupplierResult("pending", "SUP-2")]))
    o, _ = stars(funded)
    assert osvc.process_order(o.pk) == "pending"
    o.refresh_from_db()
    assert o.status == "processing"


def test_supplier_failure_refunds_exactly_once(funded, use_supplier):
    use_supplier(FakeSupplier(submit=[SupplierResult("failed", "", "no stock")]))
    o, _ = stars(funded)
    assert osvc.process_order(o.pk) == "failed"
    o.refresh_from_db()
    assert o.status == "failed" and bal(funded) == 1_000_000
    assert osvc.fail_order(None, o.pk, "again", system=True).status == "failed"  # idempotent
    assert WalletTransaction.objects.filter(tx_type="refund").count() == 1 and bal(funded) == 1_000_000
    assert Notification.objects.filter(kind="order_failed").count() == 1


def test_permanent_supplier_error_refunds(funded, use_supplier):
    use_supplier(FakeSupplier(submit=[SupplierPermanentError("bad recipient")]))
    o, _ = stars(funded)
    assert osvc.process_order(o.pk) == "failed" and bal(funded) == 1_000_000


def test_temporary_error_retries_then_manual_without_refund(funded, use_supplier):
    from django.utils import timezone
    fake = use_supplier(FakeSupplier(submit=[SupplierTemporaryError("timeout")], check=[SupplierResult("not_found")]))
    o, _ = stars(funded)
    results = []
    for _ in range(osvc.MAX_ATTEMPTS):
        results.append(osvc.process_order(o.pk))
        SupplierTransaction.objects.filter(order=o).update(next_attempt_at=None, lease_until=None)
    assert results[-1] == "manual" and set(results[:-1]) == {"retry"}
    o.refresh_from_db()
    assert o.status == "manual_processing" and bal(funded) == 1_000_000 - 19_000  # funds still reserved
    assert Notification.objects.filter(kind="order_alert").count() == 1


def test_ambiguous_attempt_is_checked_before_resubmitting(funded, use_supplier):
    """First submit times out (outcome unknown). Next run must check(); if supplier already has it, no 2nd submit."""
    fake = use_supplier(FakeSupplier(submit=[SupplierTemporaryError("timeout")], check=[D]))
    o, _ = stars(funded)
    assert osvc.process_order(o.pk) == "retry" and fake.submits == 1
    SupplierTransaction.objects.filter(order=o).update(next_attempt_at=None)
    assert osvc.process_order(o.pk) == "completed"
    assert fake.submits == 1 and fake.checks == 1  # never double-submitted


def test_check_not_found_then_resubmit(funded, use_supplier):
    fake = use_supplier(FakeSupplier(submit=[SupplierTemporaryError("t"), D], check=[SupplierResult("not_found")]))
    o, _ = stars(funded)
    osvc.process_order(o.pk)
    SupplierTransaction.objects.filter(order=o).update(next_attempt_at=None)
    assert osvc.process_order(o.pk) == "completed" and fake.submits == 2


def test_lease_blocks_concurrent_processing(funded, use_supplier):
    fake = use_supplier(FakeSupplier(submit=[D]))
    o, _ = stars(funded)
    claim = osvc._claim(o.pk)  # worker A holds the lease
    assert claim is not None
    assert osvc.process_order(o.pk) == "skipped" and fake.submits == 0  # worker B must not call the supplier


def test_processing_completed_order_is_noop(funded, use_supplier):
    fake = use_supplier(FakeSupplier(submit=[D]))
    o, _ = stars(funded)
    osvc.process_order(o.pk)
    assert osvc.process_order(o.pk) == "skipped" and fake.submits == 1


def test_sweeper_picks_up_stuck_orders(funded, use_supplier):
    use_supplier(FakeSupplier(submit=[D]))
    o, _ = stars(funded)
    assert osvc.sweep_orders() == ["completed"]


# ---- admin actions
def test_admin_complete_manual_requires_reference_and_is_idempotent(funded, staff):
    o, _ = stars(funded)
    osvc.process_order(o.pk)
    with pytest.raises(ServiceError):
        osvc.complete_manual(staff, o.pk, "  ")
    osvc.complete_manual(staff, o.pk, "tg-msg-123")
    osvc.complete_manual(staff, o.pk, "tg-msg-123")
    o.refresh_from_db()
    assert o.status == "completed" and o.external_id == "manual:tg-msg-123"
    assert Notification.objects.filter(kind="order_completed").count() == 1


def test_admin_cannot_complete_or_fail_processing_order(funded, staff):
    o, _ = stars(funded)  # still PROCESSING: a supplier call could be in flight
    with pytest.raises(InvalidState):
        osvc.complete_manual(staff, o.pk, "x")
    with pytest.raises(InvalidState):
        osvc.fail_order(staff, o.pk, "nope")
    assert bal(funded) == 1_000_000 - 19_000


def test_admin_fail_manual_refunds_once_and_cannot_fail_completed(funded, staff):
    o, _ = stars(funded)
    osvc.process_order(o.pk)
    osvc.fail_order(staff, o.pk, "customer asked")
    osvc.fail_order(staff, o.pk, "again")
    assert bal(funded) == 1_000_000 and WalletTransaction.objects.filter(tx_type="refund").count() == 1
    o2, _ = stars(funded, key="key-00000002")
    osvc.process_order(o2.pk)
    osvc.complete_manual(staff, o2.pk, "ok")
    with pytest.raises(InvalidState):
        osvc.fail_order(staff, o2.pk, "late")


def test_requeue_returns_to_processing(funded, staff, use_supplier):
    o, _ = stars(funded)
    osvc.process_order(o.pk)  # manual
    osvc.requeue(staff, o.pk)
    use_supplier(FakeSupplier(submit=[D]))
    assert osvc.process_order(o.pk) == "completed"


# ---- API
def test_order_api_flow_and_permissions(funded, other, staff):
    c = client_for(funded)
    body = {"recipient_username": "bob_user", "idempotency_key": "api-key-0001", "quantity": 100}
    r1 = c.post("/api/stars/orders/", body, format="json")
    r2 = c.post("/api/stars/orders/", body, format="json")
    assert (r1.status_code, r2.status_code) == (201, 200) and r1.data["id"] == r2.data["id"]
    assert r1.data["total_price"] == 19_000 and "external_id" not in r1.data
    assert c.get("/api/wallet/").data["balance"] == 1_000_000 - 19_000
    assert len(c.get("/api/orders/").data) == 1
    assert client_for(other).get(f"/api/orders/{r1.data['id']}/").status_code == 404
    assert client_for(other).get("/api/orders/").data == []
    assert c.get("/api/admin/orders/").status_code == 403
    assert client_for(staff).get("/api/admin/orders/").status_code == 200
    assert c.post("/api/stars/orders/", {**body, "idempotency_key": "api-key-0002", "quantity": "x"}, format="json").status_code == 400


def test_api_ignores_client_supplied_price(funded):
    r = client_for(funded).post("/api/stars/orders/", {"recipient_username": "bob_user", "idempotency_key": "api-key-0003",
                                                       "quantity": 100, "total_price": 1, "unit_price": 1}, format="json")
    assert r.data["total_price"] == 19_000


def test_unauthenticated_cannot_order(db):
    from rest_framework.test import APIClient
    assert APIClient().post("/api/stars/orders/", {}, format="json").status_code == 401


def test_stars_packages_priced_from_settings(superadmin, user):
    from apps.stars.models import StarsPackage
    for q in (100, 50):
        StarsPackage.objects.create(quantity=q)
    d = client_for(user).get("/api/stars/packages/").data
    assert [p["price"] for p in d["packages"]] == [50 * 190, 100 * 190]
    client_for(superadmin).put("/api/admin/settings/", {"stars_unit_price": 200}, format="json")
    assert client_for(user).get("/api/stars/packages/").data["packages"][0]["price"] == 10_000


def test_gift_catalog_admin_only_edit_and_filters(user, superadmin, gift):
    assert client_for(user).post("/api/admin/gifts/", {"name": "x", "price": 1}, format="json").status_code == 403
    r = client_for(superadmin).post("/api/admin/gifts/", {"name": "Rose", "price": 20000, "category": "flowers"}, format="json")
    assert r.status_code == 201
    assert client_for(superadmin).post("/api/admin/gifts/", {"name": "Bad", "price": 0}, format="json").status_code == 400
    d = client_for(user).get("/api/gifts/?category=flowers").data
    assert [g["name"] for g in d["gifts"]] == ["Rose"] and set(d["categories"]) == {"toys", "flowers"}
    assert [g["name"] for g in client_for(user).get("/api/gifts/?q=ted").data["gifts"]] == ["Teddy"]


# ---- Premium is a normal, wallet-charged order (no longer a manual request)
def premium(u, months=3, key="prem-key-0001", name="bob_user", **kw):
    return osvc.create_order(u, "premium", name, key, months=months, **kw)


def test_premium_order_debits_configured_price(funded):
    o, created = premium(funded, 3)
    assert created and o.kind == "premium" and o.months == 3 and o.total_price == 154_875
    assert bal(funded) == 1_000_000 - 154_875
    assert WalletTransaction.objects.filter(tx_type="purchase", amount=-154_875).count() == 1


def test_premium_price_comes_from_settings(funded, superadmin):
    client_for(superadmin).put("/api/admin/settings/", {"premium_6m_price": 200_000}, format="json")
    assert premium(funded, 6)[0].total_price == 200_000


def test_premium_one_month_blocked_until_configured(funded, superadmin):
    with pytest.raises(ServiceError) as e:
        premium(funded, 1)
    assert e.value.code == "price_not_configured" and bal(funded) == 1_000_000 and Order.objects.count() == 0
    client_for(superadmin).put("/api/admin/settings/", {"premium_1m_price": 60_000}, format="json")
    assert premium(funded, 1, key="prem-key-0002")[0].total_price == 60_000


@pytest.mark.parametrize("m", [0, 2, 24, -1, None, True, "3", 3.0])
def test_premium_invalid_months(funded, m):
    with pytest.raises(ServiceError):
        premium(funded, m)
    assert Order.objects.count() == 0 and bal(funded) == 1_000_000


def test_premium_idempotent_and_conflicting(funded):
    a, c1 = premium(funded, 3)
    b, c2 = premium(funded, 3)
    assert (c1, c2) == (True, False) and a.pk == b.pk and bal(funded) == 1_000_000 - 154_875
    with pytest.raises(IdempotencyConflict):
        premium(funded, 6)


def test_premium_insufficient_balance(user):
    with pytest.raises(InsufficientFunds):
        premium(user, 3)
    assert Order.objects.count() == 0


def test_premium_manual_fallback_then_admin_complete_or_refund(funded, staff):
    o, _ = premium(funded, 3)
    assert osvc.process_order(o.pk) == "manual"  # no supplier: waits for a human, funds stay held
    o.refresh_from_db()
    assert o.status == "manual_processing" and bal(funded) == 1_000_000 - 154_875
    osvc.fail_order(staff, o.pk, "cannot fulfil")
    assert bal(funded) == 1_000_000 and WalletTransaction.objects.filter(tx_type="refund", amount=154_875).count() == 1


def test_premium_supplier_receives_months_and_completes_only_on_verification(funded, use_supplier):
    seen = []

    class Fake(FakeSupplier):
        def submit(self, req):
            seen.append(req)
            return super().submit(req)
    use_supplier(Fake(submit=[D]))
    o, _ = premium(funded, 12)
    assert osvc.process_order(o.pk) == "completed" and seen[0].months == 12 and seen[0].kind == "premium"


def test_premium_api(funded, other):
    c = client_for(funded)
    body = {"recipient_username": "bob_user", "idempotency_key": "prem-api-0001", "months": 3}
    r1, r2 = c.post("/api/premium/orders/", body, format="json"), c.post("/api/premium/orders/", body, format="json")
    assert (r1.status_code, r2.status_code) == (201, 200) and r1.data["months"] == 3 and r1.data["total_price"] == 154_875
    assert c.post("/api/premium/orders/", {**body, "idempotency_key": "prem-api-0002", "months": "abc"}, format="json").status_code == 400
    assert c.post("/api/premium/orders/", {"recipient_username": "bob_user", "idempotency_key": "prem-api-0003"}, format="json").status_code == 400
    plans = c.get("/api/premium/").data
    assert {p["months"]: p["price"] for p in plans["plans"]} == {1: None, 3: 154_875, 6: 215_000, 12: 375_000}
    assert client_for(other).get("/api/orders/").data == []


def test_leaderboard_counts_only_completed_orders(funded, use_supplier):
    from django.contrib.auth import get_user_model
    other = get_user_model().objects.create(username="u-lb", telegram_id=4242, first_name="Ali")
    use_supplier(FakeSupplier(submit=[D]))
    o, _ = stars(funded)
    osvc.process_order(o.pk)
    data = client_for(other).get("/api/leaderboard/").json()
    assert [r["rank"] for r in data["top"]] == [1]  # Ali bought nothing: not listed
    assert data["top"][0]["spent"] == o.total_price and data["top"][0]["stars"] == o.quantity
    assert data["top"][0]["name"] == "@ali***"  # masked username, never the Telegram ID
    assert data["me"] is None
    mine = client_for(funded).get("/api/leaderboard/").json()
    assert mine["me"]["rank"] == 1 and mine["top"][0]["me"] is True