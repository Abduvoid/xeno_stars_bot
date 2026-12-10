"""TgSuperstars Partner API adapter, written against https://partner.tgsuperstars.com/en/docs.

Prepaid USDT balance: POST /orders debits it at once and the order is delivered by the supplier. We only report
"delivered" when the supplier says status=completed. A supplier status of failed/canceled is only final (and the
customer is only refunded by us) when the supplier says refunded=true: failed with refunded=false means the
supplier is reviewing a transfer that may have been sent, so we neither complete nor refund nor re-order.
Our order id is the idempotency_key, so retrying a call can never debit twice.
"""
import hashlib
import hmac
import json
import logging
import time

import httpx
from django.conf import settings
from django.core.cache import cache

from apps.dashboard.theme import emoji as E
from apps.notifications.services import notify_admin
from .base import (SupplierAuthError, SupplierPermanentError, SupplierRequest, SupplierResult, SupplierService,
                   SupplierTemporaryError)

log = logging.getLogger(__name__)
STARS_MIN, STARS_MAX = 50, 50_000
PREMIUM_MONTHS = (3, 6, 12)
TIMESTAMP_TOLERANCE = 600  # seconds; every webhook retry carries a fresh timestamp


def _error_code(data) -> str:
    err = data.get("error") if isinstance(data, dict) else None
    if isinstance(err, dict):
        err = err.get("code")
    return str(err or (data.get("code") if isinstance(data, dict) else "") or "")[:60]


def _hex(secret: str, payload: bytes) -> str:
    return hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()


class TgSuperstarsSupplier(SupplierService):
    def _call(self, method, path, body=None):
        key = settings.TGSUPERSTARS_API_KEY
        if not key:
            raise SupplierTemporaryError("TGSUPERSTARS_API_KEY is not configured")
        try:
            r = httpx.request(method, f"{settings.TGSUPERSTARS_BASE_URL.rstrip('/')}{path}", json=body,
                              headers={"Authorization": f"Bearer {key}"}, timeout=20)
        except httpx.HTTPError:
            raise SupplierTemporaryError("tgsuperstars unreachable")  # never include the URL or headers
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code < 300:
            return data
        code = _error_code(data)
        msg = f"{r.status_code} {code}".strip()
        if r.status_code in (401, 402, 403) or code in ("insufficient_balance", "partner_inactive"):
            # Our account problem (key, balance, activation), not the customer's: never refund for these.
            if cache.add("tgs:account-alert", 1, 3600):
                notify_admin("supplier_balance", f"{E('warn')} TgSuperstars: {msg}. Balansni to'ldiring yoki API kalitni tekshiring; "
                                                 "buyurtmalar qo'lda ko'rib chiqishga tushishi mumkin.")
            raise SupplierTemporaryError(msg)
        if r.status_code in (408, 425, 429) or r.status_code >= 500:
            raise SupplierTemporaryError(msg)
        raise SupplierPermanentError(msg)

    @staticmethod
    def _unsupported(req: SupplierRequest) -> str | None:
        if req.kind == "stars":
            if req.quantity is None or not STARS_MIN <= req.quantity <= STARS_MAX:
                return f"TgSuperstars Stars miqdori {STARS_MIN}–{STARS_MAX} oralig'ida bo'lishi kerak"
        elif req.kind == "premium":
            if req.months not in PREMIUM_MONTHS:
                return "TgSuperstars Premium faqat 3, 6 yoki 12 oy"
        else:
            return "TgSuperstars Gift yetkazmaydi"
        return None

    def _result(self, d: dict) -> SupplierResult:
        status, oid = str(d.get("status", "")), str(d.get("order_id", ""))
        if status == "completed" and oid:
            return SupplierResult("delivered", oid, raw=d)
        if status in ("failed", "canceled"):
            if d.get("refunded") is True:
                return SupplierResult("failed", oid, "Supplier could not deliver; funds returned to us", d)
            return SupplierResult("pending", oid, "supplier reviewing; not final", d)
        if status == "partial":
            return SupplierResult("manual", oid, "partial delivery: needs a human", d)
        return SupplierResult("pending", oid, raw=d)

    def _create(self, req: SupplierRequest) -> SupplierResult:
        recipient = "@" + req.recipient_username.lstrip("@")
        params = ({"quantity": req.quantity} if req.kind == "stars" else {"months": req.months})
        data = self._call("POST", "/orders", {"type": req.kind, "idempotency_key": req.request_id,
                                              "params": {**params, "recipient": recipient}})
        return self._result(data)

    def submit(self, req: SupplierRequest) -> SupplierResult:
        why = self._unsupported(req)
        if why:
            return SupplierResult("manual", message=why)
        return self._create(req)

    def check(self, req: SupplierRequest) -> SupplierResult:
        why = self._unsupported(req)
        if why:
            return SupplierResult("manual", message=why)
        if not req.external_id:
            return self._create(req)  # same idempotency_key: returns the existing order, never a second debit
        try:
            return self._result(self._call("GET", f"/orders/{req.external_id}"))
        except SupplierPermanentError as e:
            if str(e).startswith("404"):
                return SupplierResult("not_found")
            raise

    def parse_callback(self, headers, body: bytes):
        secret = settings.TGSUPERSTARS_WEBHOOK_SECRET
        if not secret:
            raise SupplierAuthError()
        h = {k.lower(): v for k, v in headers.items()}
        v2, ts = h.get("x-signature-v2", ""), h.get("x-timestamp", "")
        if v2:
            if not ts.isdigit() or abs(time.time() - int(ts)) > TIMESTAMP_TOLERANCE:
                raise SupplierAuthError()
            ok = hmac.compare_digest(v2.encode(), _hex(secret, f"{ts}.".encode() + body).encode())
        else:
            ok = hmac.compare_digest(h.get("x-signature", "").encode(), _hex(secret, body).encode())
        if not ok:
            raise SupplierAuthError()
        payload = json.loads(body)
        oid, data = str(payload["order_id"]), payload.get("data") or {}
        if payload["event"] == "order.refunded":
            reason = str(data.get("reason", ""))
            if reason.endswith(("_failed", "_canceled")):
                return oid, SupplierResult("failed", oid, f"refunded by supplier: {reason}", payload)
            return oid, SupplierResult("manual", oid, f"supplier refund ({reason}): needs a human", payload)
        return oid, self._result({**data, "order_id": data.get("order_id", oid)})
