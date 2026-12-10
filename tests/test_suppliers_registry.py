import pytest
from apps.dashboard import store
from apps.suppliers import registry
from apps.suppliers.manual import ManualSupplier
from apps.suppliers.models import Supplier
from apps.wallet.errors import ServiceError


class O:
    gift_id = None


def test_unknown_kind_degrades_to_manual_not_to_a_fake(db, caplog):
    Supplier.objects.create(name="X", slug="x", kind="nonexistent", priority=1)
    row, impl = registry.get_supplier(O())
    assert isinstance(impl, ManualSupplier) and row.kind == "manual"
    assert "no registered adapter" in caplog.text


def test_registered_adapter_is_used(db, monkeypatch):
    Supplier.objects.create(name="Real", slug="real", kind="real", priority=1)
    sentinel = object()
    monkeypatch.setitem(registry.ADAPTERS, "real", lambda: sentinel)
    assert registry.get_supplier(O())[1] is sentinel
    assert registry.get_adapter_for_slug("real")[1] is sentinel
    assert registry.get_adapter_for_slug("manual") == (None, None)


def test_no_prices_in_code_and_missing_setting_is_an_error(db):
    from apps.dashboard.models import SystemSetting
    assert all(v is None for v in store.DEFAULTS.values())
    assert store.get_int("stars_unit_price") == 190  # seeded by migration, now just a DB row
    SystemSetting.objects.filter(key="stars_unit_price").delete()
    assert store.get_int("stars_unit_price") is None
    with pytest.raises(ServiceError) as e:
        store.require_int("stars_unit_price")
    assert e.value.code == "price_not_configured"
