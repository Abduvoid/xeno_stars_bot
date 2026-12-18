"""Order cost and profit: real rates only, unknown stays unknown, the admin's figure is never overwritten."""
from datetime import date
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.dashboard import store
from apps.orders import costs
from apps.orders.models import Order
from apps.suppliers.fragment_uz import FragmentUzSupplier
from apps.suppliers.models import Supplier, SupplierTransaction
from apps.users.models import ReferralReward
from tests.conftest import client_for

pytestmark = pytest.mark.django_db


@pytest.fixture
def rates(monkeypatch, settings):
    settings.FRAGMENTAPI_UZ_KEY = "test"
    replies = {"/stars/pricing": {"price": {"ton": "20", "usd": "15"}},
               "/premium/pricing": {"packages": [{"months": 3, "ton": "17", "usd": "12"}]},
               "/wallet/balance": {"balance_ton": "10.05"}}
    monkeypatch.setattr(FragmentUzSupplier, "_post", lambda self, path, body, **kw: replies[path])
    monkeypatch.setattr(costs, "usd_rate", lambda day: Decimal("12000"))
    return replies


def _done(user, supplier_kind="fragment_uz", kind="stars", total=20_500, raw=None, **kw):
    s, _ = Supplier.objects.get_or_create(slug=supplier_kind, defaults={"name": supplier_kind, "kind": supplier_kind})
    if kind == "stars":
        kw.setdefault("quantity", 100)
    o = Order.objects.create(user=user, kind=kind, recipient_username="carol", unit_price=total, total_price=total,
                             status="completed", completed_at=timezone.now(), supplier=s,
                             idempotency_key=f"cost-{Order.objects.count()}", **{"external_id": "77", **kw})
    if raw is not None:
        SupplierTransaction.objects.create(order=o, supplier=s, request_id=o.public_id, raw=raw)
    return o


def test_stars_and_premium_cost_use_the_official_rate(user, rates):
    a, b = _done(user), _done(user, kind="premium", months=3, total=154_000)
    assert costs.fill() == 2
    a.refresh_from_db(); b.refresh_from_db()
    assert (a.cost_price, b.cost_price) == (18_000, 144_000)  # 100 × $0.015 × 12000; $12 × 12000
    assert costs.fill() == 0


def test_admins_own_ton_price_uses_the_ton_really_spent(user, rates):
    store.set_int("ton_cost_uzs", 9_000)
    o = _done(user, raw={"payment_method": "TON", "cost": "2.1"})
    costs.fill(); o.refresh_from_db()
    assert o.cost_price == 18_900


def test_gift_and_referral_gift_cost(user, rates, gift):
    gift.star_count = 25; gift.save()
    o = _done(user, "telegram_gift", kind="gift", gift=gift)
    r = ReferralReward.objects.create(user=user, number=1, status="sent", star_count=15, sent_at=timezone.now())
    costs.fill(); o.refresh_from_db(); r.refresh_from_db()
    assert (o.cost_price, r.cost_price) == (4_500, 2_700)


def test_manual_delivery_is_never_priced_automatically(user, rates):
    o = _done(user, external_id="manual:by hand")
    assert costs.fill() == 0
    o.refresh_from_db()
    assert o.cost_price is None


def test_unavailable_rate_leaves_the_cost_unknown(user, rates, monkeypatch):
    def boom(day):
        raise TimeoutError
    monkeypatch.setattr(costs, "usd_rate", boom)
    o = _done(user)
    assert costs.fill() == 0
    o.refresh_from_db()
    assert o.cost_price is None


def test_usd_rate_reads_the_day_and_rejects_nonsense(monkeypatch):
    class R:
        body = [{"Ccy": "USD", "Rate": "12213.08"}]
        def raise_for_status(self): pass
        def json(self): return self.body
    seen = []
    monkeypatch.setattr(costs.httpx, "get", lambda url, timeout: seen.append(url) or R())
    assert costs.usd_rate(date(2026, 12, 16)) == Decimal("12213.08") and "2026-12-16" in seen[0]
    R.body = [{"Ccy": "USD", "Rate": "0"}]
    with pytest.raises(ValueError):
        costs.usd_rate(date(2026, 12, 16))


def test_stats_profit_and_missing_costs(staff, user):
    _done(user, total=20_500, cost_price=18_000)
    unknown = _done(user, kind="premium", months=1, total=43_000)
    ReferralReward.objects.create(user=user, number=1, status="sent", star_count=15, sent_at=timezone.now(), cost_price=1_000)
    for days in ("7", "all"):
        r = client_for(staff).get(f"/api/admin/stats/?days={days}").json()
        p = r["profit"]
        assert r["orders"]["sales"] == 63_500 and r["users"]["buyers"] == 1
        assert (p["net"], p["sales"], p["cost"], p["referral_gifts"]) == (1_500, 20_500, 18_000, 1_000)
        assert p["missing"]["count"] == 1 and p["missing"]["sales"] == 43_000
        assert p["missing"]["orders"][0]["id"] == str(unknown.public_id)
        assert r["orders"]["by_kind"]["stars"]["profit"] == 2_500 and r["orders"]["by_kind"]["premium"]["profit"] == 0
        assert r["series"][-1]["profit"] == 2_500


def test_set_cost_permissions_and_validation(staff, user):
    o = _done(user, kind="premium", months=1, total=43_000)
    url = f"/api/admin/orders/{o.public_id}/cost/"
    assert client_for(user).post(url, {"cost": 1}, format="json").status_code == 403
    for bad in (-1, 1.5, "100", True, None):
        assert client_for(staff).post(url, {"cost": bad}, format="json").status_code == 400
    assert client_for(staff).post(url, {"cost": 38_000}, format="json").json()["cost_price"] == 38_000
    Order.objects.filter(pk=o.pk).update(status="manual_processing")
    assert client_for(staff).post(url, {"cost": 1}, format="json").status_code == 409


def test_manual_completion_accepts_a_cost(staff, user):
    o = _done(user, kind="premium", months=1, total=43_000)
    Order.objects.filter(pk=o.pk).update(status="manual_processing")
    url, c = f"/api/admin/orders/{o.public_id}/complete/", client_for(staff)
    assert c.post(url, {"reference": "x", "cost": "38 ming"}, format="multipart").status_code == 400
    o.refresh_from_db()
    assert o.status == "manual_processing"
    assert c.post(url, {"reference": "x", "cost": "38000"}, format="multipart").json()["cost_price"] == 38_000


def test_funds(staff, user, rates, monkeypatch):
    from apps.notifications import telegram
    monkeypatch.setattr(telegram, "call_api", lambda m, p: {"amount": 12})
    assert client_for(user).get("/api/admin/funds/").status_code == 403
    assert client_for(staff).get("/api/admin/funds/").json() == {"ton": 10.05, "stars_left": 500, "bot_stars": 12}


def test_premium_1m_cost_is_the_admins_fixed_figure(user, settings):
    settings.FRAGMENTAPI_UZ_KEY = ""  # nothing else may be priced: only the fixed 1-month figure applies
    assert store.get_int("premium_1m_cost") == 36_000  # seeded by migration
    unknown = _done(user, kind="premium", months=1, total=43_000)
    typed = _done(user, kind="premium", months=1, total=43_000, cost_price=40_000)
    three = _done(user, kind="premium", months=3, total=154_000)
    assert costs.fill() == 1
    for o in (unknown, typed, three):
        o.refresh_from_db()
    assert (unknown.cost_price, typed.cost_price, three.cost_price) == (36_000, 40_000, None)
    assert unknown.total_price == 43_000  # what the customer paid is untouched
    assert costs.fill() == 0


def test_manual_completion_of_1m_premium_defaults_to_the_fixed_cost(staff, user):
    blank = _done(user, kind="premium", months=1, total=43_000)
    typed = _done(user, kind="premium", months=1, total=43_000)
    Order.objects.filter(pk__in=[blank.pk, typed.pk]).update(status="manual_processing", completed_at=None)
    c = client_for(staff)
    r = c.post(f"/api/admin/orders/{blank.public_id}/complete/", {"reference": "x"}, format="multipart").json()
    assert (r["cost_price"], r["total_price"]) == (36_000, 43_000)
    r = c.post(f"/api/admin/orders/{typed.public_id}/complete/", {"reference": "x", "cost": "41000"}, format="multipart")
    assert r.json()["cost_price"] == 41_000  # a figure the admin types always wins


def test_without_the_setting_a_1m_premium_cost_stays_unknown(user, settings):
    from apps.dashboard.models import SystemSetting
    settings.FRAGMENTAPI_UZ_KEY = ""
    SystemSetting.objects.filter(key="premium_1m_cost").delete()
    o = _done(user, kind="premium", months=1, total=43_000)
    assert costs.fill() == 0
    o.refresh_from_db()
    assert o.cost_price is None


def test_premium_1m_cost_is_admin_only(superadmin, user):
    assert client_for(superadmin).get("/api/admin/settings/").json()["premium_1m_cost"] == 36_000
    assert "premium_1m_cost" not in client_for(user).get("/api/public/settings/").json()
