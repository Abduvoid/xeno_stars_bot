from .models import AuditLog, SystemSetting

# Valid setting keys ONLY. No prices live in code: values are seeded once by migration
# (dashboard.0002_seed_settings) and from then on exist only in the database. None = not configured.
KEYS = (
    "stars_unit_price", "stars_min_qty", "stars_max_qty", "min_deposit", "max_deposit",
    "premium_1m_price", "premium_3m_price", "premium_6m_price", "premium_12m_price",
    "supplier_low_balance",
    "nft_fee_percent", "min_withdrawal", "nft_transfer_stars",
    "gift_markup_percent",
    "ton_cost_uzs",  # what 1 TON really costs the admin; unset or 0 = use the official rate
    # What a 1-month Premium costs the admin (so'm), for profit only: no supplier sells it, so it is always
    # delivered by hand. Customers still pay premium_1m_price. Unset = cost unknown until typed per order.
    "premium_1m_cost",
)
DEFAULTS = dict.fromkeys(KEYS)  # kept for callers that iterate keys


def get_int(key):
    if key not in DEFAULTS:
        raise KeyError(key)
    row = SystemSetting.objects.filter(key=key).first()
    return None if row is None else int(row.value)


def require_int(key):
    """Like get_int but a missing setting is a clear, user-facing configuration error (never a silent default)."""
    from apps.wallet.errors import ServiceError
    v = get_int(key)
    if v is None:
        raise ServiceError(f"'{key}' is not configured by the administrator", "price_not_configured", 409)
    return v


def set_int(key, value):
    if key not in DEFAULTS:
        raise KeyError(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("value must be a non-negative integer")
    if key == "stars_unit_price" and value == 0:
        raise ValueError("stars_unit_price must be positive")
    if key == "nft_fee_percent" and value > 99:
        raise ValueError("nft_fee_percent must be 0..99")
    if key == "gift_markup_percent" and value > 500:
        raise ValueError("gift_markup_percent must be 0..500")
    SystemSetting.objects.update_or_create(key=key, defaults={"value": str(value)})


def audit(actor, action, target=None, **metadata):
    AuditLog.objects.create(
        actor=actor, action=action,
        target_type=type(target).__name__ if target is not None else "",
        target_id=str(getattr(target, "pk", "")) if target is not None else "",
        metadata=metadata,
    )
