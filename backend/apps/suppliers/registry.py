"""Maps a Supplier row to a real adapter. Each adapter must be written against a supplier's own documented API.
Orders no adapter can handle fall back to Manual Processing and an admin must fulfil them. Nothing is simulated."""
import logging

from django.conf import settings

from .manual import ManualSupplier
from .models import Supplier
from .fragment_uz import FragmentUzSupplier
from .telegram_gift import TelegramGiftSupplier
from .tgsuperstars import TgSuperstarsSupplier

log = logging.getLogger(__name__)

# kind -> callable returning a SupplierService.
ADAPTERS: dict = {"tgsuperstars": TgSuperstarsSupplier, "fragment_uz": FragmentUzSupplier,
                  "telegram_gift": TelegramGiftSupplier}


def _manual_row():
    row, _ = Supplier.objects.get_or_create(slug="manual", defaults={"name": "Manual", "kind": "manual"})
    return row


def _ensure_configured_rows():
    """A supplier whose API key is in the environment gets its row (an admin can still deactivate it)."""
    if settings.TGSUPERSTARS_API_KEY:
        Supplier.objects.get_or_create(slug="tgsuperstars", defaults={"name": "TgSuperstars", "kind": "tgsuperstars", "priority": 10})
    if settings.FRAGMENTAPI_UZ_KEY:
        Supplier.objects.get_or_create(slug="fragment-uz", defaults={"name": "fragment-api.uz", "kind": "fragment_uz", "priority": 20})


def get_supplier(order):
    """(Supplier row, SupplierService). Unknown/unconfigured kinds degrade to Manual, loudly."""
    _ensure_configured_rows()
    row = order.gift.supplier if order.gift_id and order.gift.supplier_id else None
    if row is None and order.gift_id and order.gift.star_count and order.gift.supplier_ref:
        # One of Telegram's own gifts: the bot sends it itself. Switching this row off makes them manual.
        row, _ = Supplier.objects.get_or_create(slug="telegram-gifts", defaults={
            "name": "Telegram Gift (bot)", "kind": "telegram_gift", "priority": 1000})
        if not row.is_active:
            row = _manual_row()
    if row is None or not row.is_active:  # the gift sender cannot deliver anything else
        row = Supplier.objects.filter(is_active=True).exclude(kind="telegram_gift").first() or _manual_row()
    if row.kind == "manual":
        return row, ManualSupplier()
    factory = ADAPTERS.get(row.kind)
    if factory is None:
        log.warning("supplier %s has kind %r with no registered adapter; using manual processing", row.slug, row.kind)
        return _manual_row(), ManualSupplier()
    return row, factory()


def get_adapter_for_slug(slug):
    """Used by callbacks/balance checks. Returns (Supplier, SupplierService) or (None, None)."""
    row = Supplier.objects.filter(slug=slug, is_active=True).first()
    if row is None or row.kind == "manual" or row.kind not in ADAPTERS:
        return None, None
    return row, ADAPTERS[row.kind]()
