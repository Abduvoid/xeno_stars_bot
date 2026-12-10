import logging

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError

from apps.dashboard import store
from apps.dashboard.theme import emoji as E
from apps.notifications.services import notify_admin
from apps.wallet.errors import ServiceError
from . import registry
from .base import SupplierAuthError
from .models import SupplierTransaction

log = logging.getLogger(__name__)


def handle_callback(slug: str, headers: dict, body: bytes):
    """Inbound supplier webhook. Authenticity is verified by the adapter BEFORE anything is read from the payload;
    applying the result is idempotent, so supplier retries/replays are safe."""
    from apps.orders import services as orders  # local import: orders depends on suppliers

    row, impl = registry.get_adapter_for_slug(slug)
    if impl is None:
        raise ServiceError("Not found", "not_found", 404)
    try:
        request_id, result = impl.parse_callback(headers, body)
    except SupplierAuthError:
        log.warning("rejected callback with bad signature for supplier %s", slug)
        raise ServiceError("Forbidden", "forbidden", 403)
    except NotImplementedError:
        raise ServiceError("Not found", "not_found", 404)
    except (ValueError, KeyError, TypeError):
        raise ServiceError("Malformed callback", "bad_request", 400)
    mine = SupplierTransaction.objects.filter(supplier=row)
    stx = mine.filter(external_id=request_id).first()  # suppliers that report their own order id
    if stx is None:
        try:
            stx = mine.filter(request_id=request_id).first()
        except ValidationError:  # not one of our UUIDs
            stx = None
    if stx is None:
        log.warning("callback for unknown request %s from supplier %s", request_id, slug)
        raise ServiceError("Not found", "not_found", 404)
    return orders.apply_callback(stx.pk, result)


def check_balances():
    """Alert the admin when a supplier's prepaid balance drops below the configured threshold."""
    threshold = store.get_int("supplier_low_balance")
    alerts = []
    if not threshold:
        return alerts
    from .models import Supplier
    for row in Supplier.objects.filter(is_active=True).exclude(kind="manual"):
        _, impl = registry.get_adapter_for_slug(row.slug)
        if impl is None:
            continue
        try:
            bal = impl.get_balance()
        except Exception:
            log.exception("could not read balance of supplier %s", row.slug)
            continue
        if bal is not None and bal < threshold and cache.add(f"lowbal:{row.slug}", 1, 6 * 3600):  # at most every 6h
            notify_admin("supplier_balance", f"{E('warn')} {row.name} balansi past: {bal} (chegara {threshold}). Buyurtmalar to'xtab qolishi mumkin.")
            alerts.append(row.slug)
    return alerts
