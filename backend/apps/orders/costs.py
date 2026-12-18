"""What each delivered item cost us, in so'm, so that the admin sees profit and not only turnover.

The cost is written once per order by the periodic job, never on the delivery path: a rate that cannot be read can
never delay or fail an order. Sources, all real:
  * fragment-api.uz pricing (TON and USD) and the TON it reports as spent on the order;
  * the Central Bank's USD rate for the day of delivery (https://cbu.uz/uz/arkhiv-kursov-valyut/veb-masteram/);
  * or, when the admin has set `ton_cost_uzs`, what 1 TON really costs them.
Items the admin delivered by hand have no known cost until the admin types it: they stay NULL and are reported as
such, they are never counted as free. The exception is the 1-month Premium, which no supplier sells: its cost is the
admin's fixed figure `premium_1m_cost` when that is set.
"""
import logging
from datetime import date
from decimal import ROUND_CEILING, Decimal
from zoneinfo import ZoneInfo

import httpx
from django.conf import settings
from django.db import transaction

from apps.dashboard import store
from apps.suppliers.fragment_uz import FragmentUzSupplier, _dec
from apps.users.models import ReferralReward
from apps.wallet.errors import InvalidAmount, InvalidState, ServiceError
from .models import Order

log = logging.getLogger(__name__)
CBU_URL = "https://cbu.uz/uz/arkhiv-kursov-valyut/json/USD/{day}/"
BATCH = 50
MAX_COST = 10 ** 10


def usd_rate(day: date) -> Decimal:
    r = httpx.get(CBU_URL.format(day=day.isoformat()), timeout=15)
    r.raise_for_status()
    row = r.json()[0]
    rate = _dec(row["Rate"])
    if row["Ccy"] != "USD" or rate is None or rate <= 0:
        raise ValueError("unexpected answer from cbu.uz")
    return rate


class _Prices:
    """Prices read at most once per run."""

    def __init__(self):
        self.api, self.ton_uzs = FragmentUzSupplier(), store.get_int("ton_cost_uzs") or 0
        self._star = self._premium = None
        self._usd = {}

    def star(self) -> dict:
        if self._star is None:
            p = self.api._post("/stars/pricing", {"amount": 1000}).get("price", {})
            self._star = {k: _dec(p.get(k)) / 1000 for k in ("ton", "usd")}
        return self._star

    def premium(self, months) -> dict:
        if self._premium is None:
            self._premium = {p.get("months"): {k: _dec(p.get(k)) for k in ("ton", "usd")}
                             for p in self.api._post("/premium/pricing", {}).get("packages", [])}
        return self._premium[months]

    def uzs(self, price: dict, when, count=1, spent_ton=None) -> int:
        if self.ton_uzs:
            value = (spent_ton or price["ton"] * count) * self.ton_uzs
        else:
            day = when.astimezone(ZoneInfo(settings.TIME_ZONE)).date()
            if day not in self._usd:
                self._usd[day] = usd_rate(day)
            value = price["usd"] * count * self._usd[day]
        return int(value.to_integral_value(ROUND_CEILING))


def _order_cost(o: Order, p: _Prices) -> int:
    if o.kind == Order.Kind.GIFT:  # paid with the bot's own Stars
        return p.uzs(p.star(), o.completed_at, o.gift.star_count)
    raw = next((t.raw for t in o.supplier_txs.all() if t.supplier_id == o.supplier_id), None) or {}
    spent = _dec(raw.get("cost")) if raw.get("payment_method") == "TON" else None
    if o.kind == Order.Kind.STARS:
        return p.uzs(p.star(), o.completed_at, o.quantity, spent)
    return p.uzs(p.premium(o.months), o.completed_at, 1, spent)


def fill_premium_1m() -> int:
    """Give every delivered 1-month Premium without a cost the admin's fixed figure. Never overwrites a typed cost."""
    cost = store.get_int("premium_1m_cost")
    if cost is None:
        return 0
    return Order.objects.filter(status=Order.Status.COMPLETED, kind=Order.Kind.PREMIUM, months=1,
                                cost_price__isnull=True).update(cost_price=cost)


def fill() -> int:
    """Price everything delivered that has no cost yet. Returns how many were priced."""
    done = fill_premium_1m()
    if not settings.FRAGMENTAPI_UZ_KEY:
        return done
    orders = list(Order.objects.filter(status=Order.Status.COMPLETED, cost_price__isnull=True, completed_at__isnull=False,
                                       supplier__kind__in=["fragment_uz", "telegram_gift"])
                  .exclude(external_id__startswith="manual:").exclude(kind="gift", gift__star_count__isnull=True)
                  .select_related("gift").prefetch_related("supplier_txs")[:BATCH])
    rewards = list(ReferralReward.objects.filter(status=ReferralReward.Status.SENT, cost_price__isnull=True,
                                                 star_count__isnull=False, sent_at__isnull=False)[:BATCH])
    if not orders and not rewards:
        return done
    prices = _Prices()
    jobs = [(o, lambda o=o: _order_cost(o, prices)) for o in orders]
    jobs += [(r, lambda r=r: prices.uzs(prices.star(), r.sent_at, r.star_count)) for r in rewards]
    for row, cost in jobs:
        try:
            # Conditional: a cost the admin typed meanwhile is never overwritten.
            done += type(row).objects.filter(pk=row.pk, cost_price__isnull=True).update(cost_price=cost())
        except Exception as e:  # a rate is unavailable: the next run tries again
            log.warning("cost of %s %s unknown: %s", type(row).__name__, row.pk, type(e).__name__)
    return done


def check_cost(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_COST:
        raise InvalidAmount("Cost must be a whole non-negative number", "invalid_cost")
    return value


def set_cost(admin, order_id, value) -> Order:
    """The admin's own figure for a delivered order."""
    value = check_cost(value)
    with transaction.atomic():
        o = Order.objects.select_for_update(of=("self",)).select_related("gift", "user").filter(pk=order_id).first()
        if o is None:
            raise ServiceError("Order not found", "not_found", 404)
        if o.status != Order.Status.COMPLETED:
            raise InvalidState("Only completed orders have a cost")
        before, o.cost_price = o.cost_price, value
        o.save(update_fields=["cost_price", "updated_at"])
        store.audit(admin, "order.set_cost", o, before=before, after=value)
        return o
