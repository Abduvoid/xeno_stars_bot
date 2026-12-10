"""TgSuperstars adapter, exercised against the request/response shapes in its documentation. No real network."""
import hashlib
import hmac
import json
import time

import httpx
import pytest

from apps.notifications.models import Notification
from apps.orders import services as osvc
from apps.orders.models import Order
from apps.suppliers import registry, tgsuperstars as tgs
from apps.suppliers.base import (SupplierAuthError, SupplierPermanentError, SupplierRequest,
                                 SupplierTemporaryError)
from apps.suppliers.models import Supplier, SupplierTransaction
from apps.wallet import services as wallet
from apps.wallet.models import WalletTransaction

REQ = SupplierRequest(request_id="11111111-1111-1111-1111-111111111111", kind="stars", recipient_username="buyer", quantity=100)


class Resp:
    def __init__(self, status=200, data=None):
        self.status_code, self._d = status, data if data is not None else {}

    def json(self):
        if self._d is ValueError:
            raise ValueError
        return self._d


@pytest.fixture
def api(db, monkeypatch, settings):
    settings.TGSUPERSTARS_API_KEY = "pk_live_test"
    settings.TGSUPERSTARS_WEBHOOK_SECRET = "test_secret_123"
    calls = []
    queue = []

    def fake(method, url, json=None, headers=None, timeout=None):
        calls.append((method, url, json, headers))
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        return item
    monkeypatch.setattr(tgs.httpx, "request", fake)
    fake.calls, fake.queue = calls, queue
    return fake


def order_json(status="processing", **kw):
    return {"order_id": "PA-1", "type": "stars", "status": status, "quantity": 100, "recipient": "@buyer",
            "refunded": False, **kw}


def test_stars_order_request_follows_the_documented_shape(api):
    api.queue.append(Resp(200, order_json()))
    res = tgs.TgSuperstarsSupplier().submit(REQ)
    method, url, body, headers = api.calls[0]
    assert (method, url) == ("POST", "https://pay.tgsuperstars.com/api/partner/v1/orders")
    assert body == {"type": "stars", "idempotency_key": REQ.request_id, "params": {"quantity": 100, "recipient": "@buyer"}}
    assert headers == {"Authorization": "Bearer pk_live_test"}
    assert (res.state, res.external_id) == ("pending", "PA-1")  # accepted is NOT delivered


def test_premium_order_request(api):
    api.queue.append(Resp(200, order_json(type="premium")))
    tgs.TgSuperstarsSupplier().submit(SupplierRequest("rid-premium-1", "premium", "buyer", months=3))
    assert api.calls[0][2]["params"] == {"months": 3, "recipient": "@buyer"}


def test_only_completed_is_delivered(api):
    s = tgs.TgSuperstarsSupplier()
    assert s._result(order_json("completed")).state == "delivered"
    assert s._result(order_json("processing")).state == "pending"
    assert s._result({"status": "completed"}).state == "pending"  # no supplier order id: not verifiable


def test_failed_is_final_only_when_the_supplier_refunded_us(api):
    s = tgs.TgSuperstarsSupplier()
    assert s._result(order_json("failed", refunded=True)).state == "failed"
    assert s._result(order_json("canceled", refunded=True)).state == "failed"
    # transfer sent but unconfirmed: supplier is reviewing. Neither complete, nor refund, nor re-order.
    assert s._result(order_json("failed", refunded=False)).state == "pending"
    assert s._result(order_json("partial")).state == "manual"


@pytest.mark.parametrize("req", [
    SupplierRequest("r", "stars", "buyer", quantity=49),
    SupplierRequest("r", "stars", "buyer", quantity=50_001),
    SupplierRequest("r", "premium", "buyer", months=1),
    SupplierRequest("r", "gift", "buyer", gift_ref="g1"),
])
def test_unsupported_orders_go_manual_without_any_network_call(api, req):
    assert tgs.TgSuperstarsSupplier().submit(req).state == "manual"
    assert api.calls == []


@pytest.mark.parametrize("status,data", [(401, {}), (403, {"error": "partner_inactive"}), (402, {"error": "insufficient_balance"}),
                                         (429, {}), (500, {}), (503, ValueError)])
def test_account_and_server_problems_are_retryable_never_a_customer_refund(api, status, data):
    api.queue.append(Resp(status, data))
    with pytest.raises(SupplierTemporaryError):
        tgs.TgSuperstarsSupplier().submit(REQ)


def test_network_error_is_retryable_and_leaks_nothing(api):
    api.queue.append(httpx.ConnectError("boom pk_live_test"))
    with pytest.raises(SupplierTemporaryError) as e:
        tgs.TgSuperstarsSupplier().submit(REQ)
    assert "pk_live_test" not in str(e.value)


def test_a_rejected_request_is_permanent(api):
    api.queue.append(Resp(400, {"error": "bad_quantity"}))
    with pytest.raises(SupplierPermanentError):
        tgs.TgSuperstarsSupplier().submit(REQ)


def test_missing_key_is_retryable_not_a_crash(settings):
    settings.TGSUPERSTARS_API_KEY = ""
    with pytest.raises(SupplierTemporaryError):
        tgs.TgSuperstarsSupplier().submit(REQ)


def test_check_uses_the_supplier_order_id_and_otherwise_replays_the_idempotency_key(api):
    s = tgs.TgSuperstarsSupplier()
    api.queue.append(Resp(200, order_json("completed")))
    assert s.check(SupplierRequest(**{**REQ.__dict__, "external_id": "PA-1"})).state == "delivered"
    assert api.calls[-1][:2] == ("GET", "https://pay.tgsuperstars.com/api/partner/v1/orders/PA-1")
    api.queue[:] = [Resp(200, order_json())]
    s.check(REQ)
    assert api.calls[-1][0] == "POST" and api.calls[-1][2]["idempotency_key"] == REQ.request_id
    api.queue[:] = [Resp(404, {})]
    assert s.check(SupplierRequest(**{**REQ.__dict__, "external_id": "PA-9"})).state == "not_found"


# ---- webhook signatures: the documented test vector ----
VECTOR_BODY = (b'{"event": "order.completed", "order_id": "pa_6f1c2a9e-1b7d-4c3e-9a51-2f0d8e4b7c10", "data": {"order_id": '
               b'"pa_6f1c2a9e-1b7d-4c3e-9a51-2f0d8e4b7c10", "type": "stars", "status": "completed", "partner_price": "\xe2\x80\xa6", '
               b'"currency": "USD", "quantity": 250, "recipient": "@your_customer", "created_at": "2026-10-04T12:59:07.329000", '
               b'"completed_at": "2026-10-04T12:59:15.616000+00:00", "label": "\xe2\x80\xa6", "refunded": false}}')


def test_signature_matches_the_documented_vector():
    assert tgs._hex("test_secret_123", VECTOR_BODY) == "894ddfb9144d18d41b2965146364acc36b03295b8318d82951f672ce319bc20e"
    assert tgs._hex("test_secret_123", b"1791118800." + VECTOR_BODY) == "dab0cc24bb63dd061ad60abeb7313d909be63541748287f3e2154d48e14c9c3f"


def signed(body: bytes, secret="test_secret_123", ts=None):
    ts = str(int(time.time()) if ts is None else ts)
    return {"X-Signature": tgs._hex(secret, body), "X-Timestamp": ts, "X-Signature-V2": tgs._hex(secret, f"{ts}.".encode() + body)}


def test_valid_completed_webhook_is_parsed(settings):
    settings.TGSUPERSTARS_WEBHOOK_SECRET = "test_secret_123"
    oid, res = tgs.TgSuperstarsSupplier().parse_callback(signed(VECTOR_BODY), VECTOR_BODY)
    assert oid == "pa_6f1c2a9e-1b7d-4c3e-9a51-2f0d8e4b7c10" and res.state == "delivered"


@pytest.mark.parametrize("mutate", ["wrong_secret", "tampered_body", "stale", "no_signature", "future_v1_only_wrong"])
def test_forged_or_replayed_webhooks_are_rejected(settings, mutate):
    settings.TGSUPERSTARS_WEBHOOK_SECRET = "test_secret_123"
    body, headers = VECTOR_BODY, signed(VECTOR_BODY)
    if mutate == "wrong_secret":
        headers = signed(body, secret="other")
    elif mutate == "tampered_body":
        body = body.replace(b"250", b"999")
    elif mutate == "stale":
        headers = signed(body, ts=int(time.time()) - 3600)
    elif mutate == "no_signature":
        headers = {}
    else:
        headers = {"X-Signature": "00" * 32}
    with pytest.raises(SupplierAuthError):
        tgs.TgSuperstarsSupplier().parse_callback(headers, body)


def test_webhook_without_a_configured_secret_is_rejected(settings):
    settings.TGSUPERSTARS_WEBHOOK_SECRET = ""
    with pytest.raises(SupplierAuthError):
        tgs.TgSuperstarsSupplier().parse_callback(signed(VECTOR_BODY, secret=""), VECTOR_BODY)


def test_refund_event_only_fails_the_order_for_a_known_failure_reason(settings):
    settings.TGSUPERSTARS_WEBHOOK_SECRET = "test_secret_123"

    def ev(reason):
        b = json.dumps({"event": "order.refunded", "order_id": "PA-1", "data": {"order_id": "PA-1", "refund_amount": 0.75,
                                                                                 "reason": reason, "currency": "USD"}}).encode()
        return tgs.TgSuperstarsSupplier().parse_callback(signed(b), b)[1].state
    assert ev("stars_failed") == "failed" and ev("premium_canceled") == "failed"
    assert ev("something_else") == "manual"


# ---- end to end through the order engine with the real adapter and a faked HTTP layer ----
def refunds(user):
    return WalletTransaction.objects.filter(wallet__user=user, tx_type=WalletTransaction.Type.REFUND)


def place(user):
    o, _ = osvc.create_order(user, "stars", "@buyer", "idem-key-12345", quantity=50)
    return o


def test_end_to_end_order_is_delivered_only_after_supplier_confirms(funded, api):
    o = place(funded)
    api.queue[:] = [Resp(200, order_json(quantity=50))]
    assert osvc.process_order(o.pk) == "pending"
    o.refresh_from_db()
    assert o.status == Order.Status.PROCESSING and o.completed_at is None
    stx = SupplierTransaction.objects.get(order=o)
    assert stx.external_id == "PA-1" and stx.supplier.slug == "tgsuperstars"

    SupplierTransaction.objects.filter(pk=stx.pk).update(next_attempt_at=None)
    api.queue[:] = [Resp(200, order_json("completed", quantity=50))]
    assert osvc.process_order(o.pk) == "completed"
    assert api.calls[-1][0] == "GET" and api.calls[-1][1].endswith("/orders/PA-1")
    o.refresh_from_db()
    assert o.status == Order.Status.COMPLETED and o.external_id == "PA-1"


def test_end_to_end_webhook_completes_the_order_by_supplier_order_id(funded, api, client):
    o = place(funded)
    api.queue[:] = [Resp(200, order_json(quantity=50))]
    osvc.process_order(o.pk)
    body = json.dumps({"event": "order.completed", "order_id": "PA-1",
                       "data": order_json("completed", quantity=50)}).encode()
    r = client.post("/api/suppliers/tgsuperstars/callback/", data=body, content_type="application/json",
                    **{f"HTTP_{k.upper().replace('-', '_')}": v for k, v in signed(body).items()})
    assert r.status_code == 200, r.content
    o.refresh_from_db()
    assert o.status == Order.Status.COMPLETED


def test_end_to_end_supplier_refund_returns_the_customers_money_once(funded, api):
    before = wallet.balance(funded) if hasattr(wallet, "balance") else None
    o = place(funded)
    api.queue[:] = [Resp(200, order_json(quantity=50))]
    osvc.process_order(o.pk)
    SupplierTransaction.objects.filter(order=o).update(next_attempt_at=None)
    api.queue[:] = [Resp(200, order_json("failed", quantity=50, refunded=True))]
    assert osvc.process_order(o.pk) == "failed"
    assert refunds(funded).count() == 1
    if before is not None:
        assert wallet.balance(funded) == before


def test_end_to_end_failed_without_refund_does_not_refund_the_customer(funded, api):
    o = place(funded)
    api.queue[:] = [Resp(200, order_json(quantity=50))]
    osvc.process_order(o.pk)
    SupplierTransaction.objects.filter(order=o).update(next_attempt_at=None)
    api.queue[:] = [Resp(200, order_json("failed", quantity=50, refunded=False))]
    assert osvc.process_order(o.pk) == "pending"
    o.refresh_from_db()
    assert o.status == Order.Status.PROCESSING
    assert not refunds(funded).exists()


def test_out_of_balance_never_refunds_the_customer_it_parks_the_order_for_a_human(funded, api):
    o = place(funded)
    api.queue[:] = [Resp(402, {"error": "insufficient_balance"})]
    for _ in range(osvc.MAX_ATTEMPTS):
        SupplierTransaction.objects.filter(order=o).update(next_attempt_at=None, lease_until=None)
        osvc.process_order(o.pk)
    o.refresh_from_db()
    assert o.status == Order.Status.MANUAL_PROCESSING
    assert not refunds(funded).exists()


def test_row_is_created_only_when_a_key_is_configured(db, settings):
    settings.TGSUPERSTARS_API_KEY = ""
    registry._ensure_configured_rows()
    assert not Supplier.objects.filter(slug="tgsuperstars").exists()
    settings.TGSUPERSTARS_API_KEY = "pk_live_x"
    registry._ensure_configured_rows()
    assert Supplier.objects.get(slug="tgsuperstars").kind == "tgsuperstars"
