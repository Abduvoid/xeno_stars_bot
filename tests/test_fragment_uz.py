"""fragment-api.uz adapter against the shapes seen in its OpenAPI document and live read-only probes. No network."""
import httpx
import pytest

from apps.orders import services as osvc
from apps.orders.models import Order
from apps.suppliers import fragment_uz as fz, registry
from apps.suppliers.base import SupplierNotSent, SupplierPermanentError, SupplierRequest, SupplierTemporaryError
from apps.suppliers.models import Supplier, SupplierTransaction
from apps.wallet.models import WalletTransaction

REQ = SupplierRequest(request_id="11111111-1111-1111-1111-111111111111", kind="stars", recipient_username="buyer", quantity=50)


class Resp:
    def __init__(self, status=200, data=None):
        self.status_code, self._d = status, data if data is not None else {}

    def json(self):
        if self._d is ValueError:
            raise ValueError
        return self._d


def ok(result):
    return Resp(200, {"ok": True, "message": "ok", "result": result})


PRICE = ok({"amount": 50, "price": {"ton": "0.979302", "usd": "0.765", "selected": "0.979302"}})
BAL3 = ok({"balance_ton": "3.0000", "balance_usdt": None})
BAL_LOW = ok({"balance_ton": "0.1000", "balance_usdt": None})


@pytest.fixture
def api(db, monkeypatch, settings):
    settings.FRAGMENTAPI_UZ_KEY = "k" * 40
    monkeypatch.setattr(fz, "POLL_TRIES", 0)  # the post-purchase status polling has its own tests
    monkeypatch.setattr(fz.time, "sleep", lambda s: None)
    calls, queue = [], []

    def fake(url, json=None, headers=None, timeout=None):
        calls.append((url.removeprefix("https://fragment-api.uz/api/v1"), json, headers, timeout))
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
    monkeypatch.setattr(fz.httpx, "post", fake)
    fake.calls, fake.queue = calls, queue
    return fake


def paths(api):
    return [c[0] for c in api.calls]


def test_stars_purchase_checks_price_and_balance_then_buys_once(api):
    api.queue[:] = [PRICE, BAL3, ok({"order_id": 83045})]
    res = fz.FragmentUzSupplier().submit(REQ)
    assert paths(api) == ["/stars/pricing", "/wallet/balance", "/stars/buy"]
    assert api.calls[2][1] == {"username": "buyer", "amount": 50}
    assert api.calls[2][2] == {"X-API-Key": "k" * 40}
    assert (res.state, res.external_id) == ("pending", "83045")  # a buy reply is never "delivered"


def test_premium_purchase_uses_duration(api):
    api.queue[:] = [ok({"packages": [{"months": 3, "ton": "15.6", "usd": "12"}, {"months": 6, "ton": "20.8", "usd": "16"}]}),
                    ok({"balance_ton": "50"}), ok({"order_id": 7})]
    fz.FragmentUzSupplier().submit(SupplierRequest("r-premium-1", "premium", "buyer", months=6))
    assert api.calls[2][0] == "/premium/buy" and api.calls[2][1] == {"username": "buyer", "duration": 6}


def test_empty_wallet_never_attempts_a_purchase(api):
    api.queue[:] = [PRICE, BAL_LOW]
    with pytest.raises(SupplierNotSent):
        fz.FragmentUzSupplier().submit(REQ)
    assert "/stars/buy" not in paths(api)


@pytest.mark.parametrize("req", [
    SupplierRequest("r", "stars", "buyer", quantity=49),
    SupplierRequest("r", "premium", "buyer", months=1),
    SupplierRequest("r", "gift", "buyer", gift_ref="g1"),
])
def test_unsupported_orders_go_manual_without_any_call(api, req):
    assert fz.FragmentUzSupplier().submit(req).state == "manual"
    assert api.calls == []


def test_missing_key_never_sends_anything(settings):
    settings.FRAGMENTAPI_UZ_KEY = ""
    with pytest.raises(SupplierNotSent):
        fz.FragmentUzSupplier().submit(REQ)


def test_unreachable_before_sending_is_safe_to_retry(api):
    api.queue[:] = [httpx.ConnectError("x")]
    with pytest.raises(SupplierNotSent):
        fz.FragmentUzSupplier().submit(REQ)


def test_timeout_during_a_purchase_is_an_unknown_outcome_not_safe_to_retry(api):
    api.queue[:] = [PRICE, BAL3, httpx.ReadTimeout("slow")]
    with pytest.raises(SupplierTemporaryError) as e:
        fz.FragmentUzSupplier().submit(REQ)
    assert not isinstance(e.value, SupplierNotSent)


def test_server_error_on_buy_is_an_unknown_outcome(api):
    api.queue[:] = [PRICE, BAL3, Resp(502, {"ok": False, "message": "Ma'lumot olinmadi", "code": "FRAGMENT_ERROR"})]
    with pytest.raises(SupplierTemporaryError) as e:
        fz.FragmentUzSupplier().submit(REQ)
    assert not isinstance(e.value, SupplierNotSent)


def test_unknown_user_means_nothing_was_bought(api):
    api.queue[:] = [PRICE, BAL3, Resp(502, {"ok": False, "message": "Telegram foydalanuvchi topilmadi.", "code": "FRAGMENT_ERROR"})]
    with pytest.raises(SupplierPermanentError):
        fz.FragmentUzSupplier().submit(REQ)


def test_bad_key_alerts_and_is_not_a_customer_refund(api):
    api.queue[:] = [Resp(401, {"ok": False, "message": "Unauthorized"})]
    with pytest.raises(SupplierNotSent):
        fz.FragmentUzSupplier().submit(REQ)


def test_buy_without_an_order_id_is_parked_for_a_human_and_never_resent(api):
    api.queue[:] = [PRICE, BAL3, ok({})]
    assert fz.FragmentUzSupplier().submit(REQ).state == "manual"


def test_check_without_an_order_id_never_buys_again(api):
    assert fz.FragmentUzSupplier().check(REQ).state == "manual"
    assert api.calls == []


@pytest.mark.parametrize("status,state", [("completed", "delivered"), ("Success", "delivered"), ("muvaffaqiyatli", "delivered"),
                                          ("pending", "pending"), ("processing", "pending"), ("", "pending"),
                                          ("failed", "manual"), ("canceled", "manual")])
def test_status_mapping_is_conservative(api, status, state):
    api.queue[:] = [ok({"order_id": 83045, "status": status})]
    res = fz.FragmentUzSupplier().check(SupplierRequest(**{**REQ.__dict__, "external_id": "83045"}))
    assert res.state == state
    assert api.calls[0][:2] == ("/order/status", {"order_id": 83045})


def test_status_is_found_one_level_deep(api):
    api.queue[:] = [ok({"order": {"order_id": 1, "status": "completed"}})]
    assert fz.FragmentUzSupplier().check(SupplierRequest(**{**REQ.__dict__, "external_id": "1"})).state == "delivered"


# ---- end to end through the order engine ----
def place(user):
    return osvc.create_order(user, "stars", "@buyer", "idem-key-12345", quantity=50)[0]


def refunds(user):
    return WalletTransaction.objects.filter(wallet__user=user, tx_type=WalletTransaction.Type.REFUND)


def rearm(o):
    SupplierTransaction.objects.filter(order=o).update(next_attempt_at=None, lease_until=None)


def test_end_to_end_delivery_only_after_status_says_done(funded, api):
    o = place(funded)
    api.queue[:] = [PRICE, BAL3, ok({"order_id": 83045})]
    assert osvc.process_order(o.pk) == "pending"
    o.refresh_from_db()
    assert o.status == Order.Status.PROCESSING
    assert SupplierTransaction.objects.get(order=o).external_id == "83045"
    rearm(o)
    api.queue[:] = [ok({"order_id": 83045, "status": "processing"})]
    assert osvc.process_order(o.pk) == "pending"
    rearm(o)
    api.queue[:] = [ok({"order_id": 83045, "status": "completed"})]
    assert osvc.process_order(o.pk) == "completed"
    o.refresh_from_db()
    assert o.status == Order.Status.COMPLETED and o.external_id == "83045"


def test_end_to_end_an_unknown_buy_outcome_becomes_manual_and_is_never_bought_twice(funded, api):
    o = place(funded)
    api.queue[:] = [PRICE, BAL3, httpx.ReadTimeout("slow")]
    assert osvc.process_order(o.pk) == "retry"
    rearm(o)
    assert osvc.process_order(o.pk) == "manual"
    assert paths(api).count("/stars/buy") == 1
    o.refresh_from_db()
    assert o.status == Order.Status.MANUAL_PROCESSING
    assert not refunds(funded).exists()


def test_end_to_end_empty_wallet_refunds_at_once_and_tells_the_customer(funded, api):
    from apps.notifications.models import Notification
    o = place(funded)
    api.queue[:] = [PRICE, BAL_LOW]
    assert osvc.process_order(o.pk) == "failed"
    assert "/stars/buy" not in paths(api)
    o.refresh_from_db()
    assert o.status == Order.Status.FAILED and o.failure_reason == "TON yetarli emas"
    assert refunds(funded).count() == 1
    note = Notification.objects.get(chat_id=funded.telegram_id, kind="order_failed")
    assert "TON yetarli emas, admin bilan bog'laning" in note.text
    assert "fragment-api" not in note.text


def test_end_to_end_unknown_user_refunds_the_customer(funded, api):
    o = place(funded)
    api.queue[:] = [PRICE, BAL3, Resp(502, {"ok": False, "message": "Telegram foydalanuvchi topilmadi."})]
    assert osvc.process_order(o.pk) == "failed"
    assert refunds(funded).count() == 1


def test_a_failed_status_parks_the_order_instead_of_refunding(funded, api):
    o = place(funded)
    api.queue[:] = [PRICE, BAL3, ok({"order_id": 9})]
    osvc.process_order(o.pk)
    rearm(o)
    api.queue[:] = [ok({"order_id": 9, "status": "failed"})]
    assert osvc.process_order(o.pk) == "manual"
    assert not refunds(funded).exists()


def test_row_is_created_only_when_a_key_is_configured(db, settings):
    settings.TGSUPERSTARS_API_KEY = settings.FRAGMENTAPI_UZ_KEY = ""
    registry._ensure_configured_rows()
    assert not Supplier.objects.filter(slug="fragment-uz").exists()
    settings.FRAGMENTAPI_UZ_KEY = "k"
    registry._ensure_configured_rows()
    assert Supplier.objects.get(slug="fragment-uz").kind == "fragment_uz"


def test_purchase_confirms_right_away_when_status_completes(api, monkeypatch):
    monkeypatch.setattr(fz, "POLL_TRIES", 5)
    api.queue[:] = [PRICE, BAL3, ok({"order_id": 136796}),
                    ok({"order_id": 136796, "status": "processing"}),
                    ok({"order_id": 136796, "type": "stars", "status": "completed", "cost": "1.00776"})]
    res = fz.FragmentUzSupplier().submit(REQ)
    assert paths(api)[-2:] == ["/order/status", "/order/status"]
    assert api.calls[-1][1] == {"order_id": 136796}
    assert (res.state, res.external_id) == ("delivered", "136796")


def test_status_error_after_purchase_keeps_the_order_id(api, monkeypatch):
    monkeypatch.setattr(fz, "POLL_TRIES", 5)
    api.queue[:] = [PRICE, BAL3, ok({"order_id": 9}), httpx.ReadTimeout("slow")]
    res = fz.FragmentUzSupplier().submit(REQ)
    assert (res.state, res.external_id) == ("pending", "9")  # never lost, never bought again
    assert paths(api).count("/stars/buy") == 1

def test_empty_wallet_alerts_the_admin_only_once_until_it_is_topped_up(api):
    from apps.notifications.models import Notification
    alerts = lambda: Notification.objects.filter(kind="supplier_balance").count()  # noqa: E731
    for _ in range(3):
        api.queue[:] = [PRICE, BAL_LOW]
        with pytest.raises(SupplierNotSent):
            fz.FragmentUzSupplier().submit(REQ)
    assert alerts() == 1
    api.queue[:] = [PRICE, BAL3, ok({"order_id": 5})]  # topped up: buys, and re-arms the alert
    fz.FragmentUzSupplier().submit(REQ)
    api.queue[:] = [PRICE, BAL_LOW]
    with pytest.raises(SupplierNotSent):
        fz.FragmentUzSupplier().submit(REQ)
    assert alerts() == 2
