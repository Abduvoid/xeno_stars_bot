"""fragment-api.uz adapter (https://fragment-api.uz/docs). Every call is a POST with an X-API-Key header.

Written against the published OpenAPI document. Its responses for /stars/buy and /order/status are NOT documented,
so this adapter is deliberately conservative:
  * "delivered" only when /order/status reports a clearly successful status for the supplier order id;
  * the API has no idempotency key, so a purchase is NEVER sent twice: if the outcome of a /buy call is unknown
    (timeout, 5xx, no order id in the reply) the order goes to manual processing for an admin to verify;
  * before buying we read the project wallet balance and the price, and refuse (alerting the admin) when the
    wallet cannot cover it, so an empty wallet never leaves a half-made purchase;
  * a supplier-reported failure is parked for a human rather than refunded automatically, until the real
    status vocabulary has been observed.
The raw supplier replies are kept on the SupplierTransaction for inspection.
"""
import logging
import time
from dataclasses import replace
from decimal import Decimal, InvalidOperation

import httpx
from django.conf import settings

from apps.dashboard.models import SystemSetting
from apps.dashboard.theme import emoji as E
from apps.notifications.services import notify_admin
from .base import (SupplierNoFunds, SupplierNotSent, SupplierPermanentError, SupplierRequest, SupplierResult, SupplierService,
                   SupplierTemporaryError)

log = logging.getLogger(__name__)
STARS_MIN, STARS_MAX = 50, 100_000
PREMIUM_MONTHS = (3, 6, 12)
POLL_TRIES, POLL_EVERY = 10, 3  # right after a purchase: up to ~30 s of status checks
GAS_MARGIN = Decimal("0.05")  # TON kept aside for network fees on top of the quoted price
DONE = {"completed", "complete", "success", "succeeded", "successful", "done", "delivered", "muvaffaqiyatli"}
FAILED = {"failed", "fail", "error", "cancelled", "canceled", "rejected", "muvaffaqiyatsiz", "xato"}


def _alert(text: str, key: str):
    """Tell the admin ONCE per problem. The flag lives in the database (shared by the web server and the worker,
    and kept across restarts) and is cleared by _resolved() once the problem is gone, so the next one alerts again."""
    _, created = SystemSetting.objects.get_or_create(key=f"alert:fragmentuz:{key}", defaults={"value": "1"})
    if created:
        notify_admin("supplier_balance", f"{E('warn')} fragment-api.uz: {text}")


def _resolved(key: str):
    SystemSetting.objects.filter(key=f"alert:fragmentuz:{key}").delete()


def _dec(v) -> Decimal | None:
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


def _find_status(result) -> str:
    """The status text of an /order/status reply; the reply layout is undocumented, so look one level deep."""
    if not isinstance(result, dict):
        return ""
    for k in ("status", "holat", "state"):
        if isinstance(result.get(k), str):
            return result[k].strip().lower()
    for v in result.values():
        if isinstance(v, dict):
            s = _find_status(v)
            if s:
                return s
    return ""


class FragmentUzSupplier(SupplierService):
    def _post(self, path, body, *, buying=False):
        key = settings.FRAGMENTAPI_UZ_KEY
        if not key:
            raise SupplierNotSent("FRAGMENTAPI_UZ_KEY is not configured")
        try:
            r = httpx.post(f"{settings.FRAGMENTAPI_UZ_BASE_URL.rstrip('/')}{path}", json=body,
                           headers={"X-API-Key": key}, timeout=120 if buying else 30)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            raise SupplierNotSent("fragment-api.uz unreachable")  # the request never left: safe to retry
        except httpx.HTTPError:
            # It may have been received. For a purchase that is an unknown outcome and must not be re-sent.
            raise (SupplierTemporaryError if buying else SupplierNotSent)("fragment-api.uz did not answer")
        try:
            data = r.json()
        except ValueError:
            data = {}
        message = str(data.get("message", "")) if isinstance(data, dict) else ""
        if r.status_code == 200 and isinstance(data, dict) and data.get("ok") is True:
            _resolved("auth")
            return data.get("result") if isinstance(data.get("result"), dict) else {}
        low = message.lower()
        if r.status_code in (401, 403):
            _alert(f"{r.status_code} (API kalit yoki IP cheklovi): {message[:120]}", "auth")
            raise SupplierNotSent(f"{r.status_code} auth")
        if r.status_code == 429:
            raise SupplierNotSent("429 rate limited")
        if "balans" in low or "yetarli" in low or "insufficient" in low:
            _alert("TON yetarli emas. fragment-api.uz hamyonini to'ldiring.", "balance")
            raise SupplierNoFunds("wallet balance too low")
        if buying:
            if "foydalanuvchi topilmadi" in low:
                raise SupplierPermanentError("Telegram user not found")  # nothing was bought
            if r.status_code in (400, 422):
                raise SupplierPermanentError(f"{r.status_code} {message[:100]}")
            raise SupplierTemporaryError(f"{r.status_code} unknown outcome")  # 5xx or ok:false: may have been bought
        raise SupplierNotSent(f"{r.status_code} {message[:100]}")

    @staticmethod
    def _unsupported(req: SupplierRequest) -> str | None:
        if req.kind == "stars":
            if req.quantity is None or not STARS_MIN <= req.quantity <= STARS_MAX:
                return f"fragment-api.uz Stars miqdori {STARS_MIN}–{STARS_MAX} oralig'ida bo'lishi kerak"
        elif req.kind == "premium":
            if req.months not in PREMIUM_MONTHS:
                return "fragment-api.uz Premium faqat 3, 6 yoki 12 oy"
        else:
            return "fragment-api.uz Gift yetkazmaydi"
        return None

    def _price_ton(self, req: SupplierRequest) -> Decimal | None:
        if req.kind == "stars":
            return _dec(self._post("/stars/pricing", {"amount": req.quantity}).get("price", {}).get("ton"))
        for p in self._post("/premium/pricing", {}).get("packages", []):
            if p.get("months") == req.months:
                return _dec(p.get("ton"))
        return None

    def submit(self, req: SupplierRequest) -> SupplierResult:
        why = self._unsupported(req)
        if why:
            return SupplierResult("manual", message=why)
        price = self._price_ton(req)
        balance = _dec(self._post("/wallet/balance", {}).get("balance_ton"))
        if price is None or balance is None:
            raise SupplierNotSent("could not read price or wallet balance")
        if balance < price + GAS_MARGIN:
            _alert(f"TON yetarli emas: hamyonda {balance} TON, kerak ~{price + GAS_MARGIN} TON. Hamyonni to'ldiring.", "balance")
            raise SupplierNoFunds("wallet balance too low")
        _resolved("balance")  # the wallet covers orders again: a future shortage alerts once more

        recipient = req.recipient_username.lstrip("@")
        if req.kind == "stars":
            result = self._post("/stars/buy", {"username": recipient, "amount": req.quantity}, buying=True)
        else:
            result = self._post("/premium/buy", {"username": recipient, "duration": req.months}, buying=True)
        order_id = result.get("order_id")
        if isinstance(order_id, bool) or not isinstance(order_id, (int, str)) or str(order_id) == "":
            # Accepted but no order id to follow: we cannot verify it, and must not buy again.
            return SupplierResult("manual", message="buyurtma yuborildi, lekin order_id qaytmadi: dashboardda tekshiring",
                                  raw=result)
        # A /buy reply alone never means delivered. Delivery usually confirms within ~10 s, so ask
        # /order/status a few times right away instead of leaving it to the next sweep.
        oid = str(order_id)
        for _ in range(POLL_TRIES):
            time.sleep(POLL_EVERY)
            try:
                res = self.check(replace(req, external_id=oid))
            except Exception:  # the purchase is made: never lose the order id, the sweeper keeps checking
                break
            if res.state != "pending":
                return res
        return SupplierResult("pending", oid, raw=result)

    def check(self, req: SupplierRequest) -> SupplierResult:
        why = self._unsupported(req)
        if why:
            return SupplierResult("manual", message=why)
        if not req.external_id:
            # A /buy call may have been made but we hold no order id, and the API has no idempotency key.
            return SupplierResult("manual", message="buyurtma yuborilgan-yuborilmagani noma'lum: fragment-api.uz "
                                                    "dashboardida tekshiring (qayta yuborilmaydi)")
        try:
            oid = int(req.external_id)
        except ValueError:
            return SupplierResult("manual", req.external_id, "noto'g'ri order_id")
        result = self._post("/order/status", {"order_id": oid})
        status = _find_status(result)
        if status in DONE:
            return SupplierResult("delivered", req.external_id, raw=result)
        if status in FAILED:
            # Not refunded automatically: whether funds were spent is unknown until the statuses are verified.
            return SupplierResult("manual", req.external_id, f"supplier status: {status}", result)
        return SupplierResult("pending", req.external_id, raw=result)
