from apps.dashboard import store

MONTHS = (1, 3, 6, 12)


def plans():
    return [{"months": m, "price": store.get_int(f"premium_{m}m_price")} for m in MONTHS]  # None = not configured
