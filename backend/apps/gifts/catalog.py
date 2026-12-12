"""The Telegram gift catalogue (Bot API getAvailableGifts) and its prices.

A synced gift costs star_count × stars_unit_price + gift_markup_percent, computed when it is shown or ordered, so it
follows the admin's settings. An admin who types a price switches that gift to the fixed price."""
import logging
from pathlib import Path

import httpx
from django.conf import settings
from django.http import FileResponse, Http404
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.dashboard import store
from apps.market.nfts import MAX_BYTES, TYPES, _sniff
from apps.notifications import telegram
from .models import Gift

log = logging.getLogger(__name__)
CATEGORY = "Telegram"


def auto_price(star_count: int) -> int | None:
    unit, markup = store.get_int("stars_unit_price"), store.get_int("gift_markup_percent")
    if not unit or markup is None:
        return None
    return (star_count * unit * (100 + markup) + 99) // 100  # rounded up to a whole so'm


def price_of(gift: Gift) -> int | None:
    """None = cannot be sold yet (price settings are missing)."""
    if gift.auto_price and gift.star_count:
        return auto_price(gift.star_count)
    return gift.price


def sync() -> dict:
    """Mirror what Telegram sells right now. Admin edits (name, price, availability) are never overwritten."""
    listed = telegram.call_api("getAvailableGifts", {})["gifts"]
    seen, created = [], 0
    for g in listed:
        sticker = g.get("sticker") or {}
        stars = g.get("star_count")
        if not g.get("id") or not stars or g.get("remaining_count") == 0 or g.get("is_premium"):
            continue
        thumb = (sticker.get("thumbnail") or {}).get("file_id", "")
        row = Gift.objects.filter(supplier_ref=g["id"]).first()
        if row is None:
            price = auto_price(stars)
            if price is None:
                raise ValueError("stars_unit_price and gift_markup_percent must be set first")
            Gift.objects.create(supplier_ref=g["id"], name=f"{sticker.get('emoji', '')} {stars} Stars".strip(),
                                category=CATEGORY, price=price, auto_price=True, star_count=stars,
                                thumb_file_id=thumb, sort_order=min(stars, 100_000))
            created += 1
        else:
            row.star_count, row.thumb_file_id, row.in_stock = stars, thumb or row.thumb_file_id, True
            row.save(update_fields=["star_count", "thumb_file_id", "in_stock"])
        seen.append(g["id"])
    gone = Gift.objects.filter(star_count__isnull=False, in_stock=True).exclude(supplier_ref__in=seen).update(in_stock=False)
    return {"listed": len(seen), "created": created, "gone": gone}


class GiftImageView(APIView):
    """The gift's sticker thumbnail, fetched once. The bot token stays on the server."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request, pk):
        row = Gift.objects.filter(pk=pk).exclude(thumb_file_id="").first()
        if row is None:
            raise Http404
        folder = Path(settings.MEDIA_ROOT) / "gifts"
        folder.mkdir(parents=True, exist_ok=True)
        path = next(folder.glob(f"{row.pk}.*"), None)
        if path is None:
            try:
                f = telegram.call_api("getFile", {"file_id": row.thumb_file_id})
                r = httpx.get(f"https://api.telegram.org/file/bot{settings.BOT_TOKEN}/{f['file_path']}", timeout=15)
                r.raise_for_status()
                if len(r.content) > MAX_BYTES:
                    raise ValueError("too large")
                path = folder / f"{row.pk}{_sniff(r.content)}"
                path.write_bytes(r.content)
            except Exception:  # never log the token-bearing URL
                log.warning("gift picture %s could not be fetched", row.pk)
                raise Http404
        resp = FileResponse(path.open("rb"), content_type=TYPES[path.suffix])
        resp["Cache-Control"] = "public, max-age=604800"
        return resp
