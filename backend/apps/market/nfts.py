"""Reads the NFT (unique) gifts on a user's Telegram profile with the documented Bot API method getUserGifts."""
import logging
from pathlib import Path

import httpx
from django.conf import settings
from django.core.cache import cache
from django.http import FileResponse, Http404
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.notifications import telegram
from apps.wallet.errors import ServiceError
from .models import NftImage

log = logging.getLogger(__name__)
MAX_BYTES = 512 * 1024
TYPES = {".webp": "image/webp", ".jpg": "image/jpeg", ".png": "image/png"}


def _parse(owned) -> dict | None:
    if owned.get("type") != "unique":
        return None
    g = owned.get("gift") or {}
    if g.get("is_burned") or not g.get("name"):
        return None
    model = g.get("model") or {}
    sticker = model.get("sticker") or {}
    thumb = sticker.get("thumbnail") or {}
    file_id = thumb.get("file_id") or ("" if sticker.get("is_animated") or sticker.get("is_video") else sticker.get("file_id"))
    colors = (g.get("backdrop") or {}).get("colors") or {}
    return {"name": g["name"], "title": g.get("base_name", ""), "number": g.get("number", 0), "model": model.get("name", ""),
            "center_color": colors.get("center_color", 0), "edge_color": colors.get("edge_color", 0), "file_id": file_id or ""}


def user_nfts(user, fresh=False) -> list[dict]:
    """NFTs currently on the profile. `fresh` skips the short cache (used before money moves)."""
    if not user.telegram_id:
        return []
    key = f"nfts:{user.telegram_id}"
    if not fresh and (hit := cache.get(key)) is not None:
        return hit
    out, offset = [], ""
    try:
        for _ in range(5):  # up to 500 NFTs
            page = telegram.call_api("getUserGifts", {
                "user_id": user.telegram_id, "offset": offset, "limit": 100, "exclude_unlimited": True,
                "exclude_limited_upgradable": True, "exclude_limited_non_upgradable": True})
            out += [n for n in map(_parse, page.get("gifts", [])) if n]
            offset = page.get("next_offset") or ""
            if not offset:
                break
    except telegram.TelegramError as e:
        log.warning("getUserGifts failed for %s: %s", user.telegram_id, e)
        raise ServiceError("Telegram'dan NFT ro'yxatini olib bo'lmadi", "gifts_unavailable", 502)
    for n in out:
        if n["file_id"]:
            NftImage.objects.update_or_create(name=n["name"], defaults={"file_id": n["file_id"]})
    cache.set(key, out, 30)
    return out


def _sniff(data: bytes) -> str:
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    raise ValueError("not an image")


class NftImageView(APIView):
    """Only pictures of NFTs this server has already seen on a profile can be requested."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request, name):
        row = NftImage.objects.filter(name=name).first()
        if row is None:
            raise Http404
        folder = Path(settings.MEDIA_ROOT) / "nft"
        folder.mkdir(parents=True, exist_ok=True)
        path = next(folder.glob(f"{row.pk}.*"), None)
        if path is None:
            try:
                f = telegram.call_api("getFile", {"file_id": row.file_id})
                r = httpx.get(f"https://api.telegram.org/file/bot{settings.BOT_TOKEN}/{f['file_path']}", timeout=15)
                r.raise_for_status()
                if len(r.content) > MAX_BYTES:
                    raise ValueError("too large")
                path = folder / f"{row.pk}{_sniff(r.content)}"
                path.write_bytes(r.content)
            except Exception:  # never log the token-bearing URL
                log.warning("NFT picture %s could not be fetched", name)
                raise Http404
        resp = FileResponse(path.open("rb"), content_type=TYPES[path.suffix])
        resp["Cache-Control"] = "public, max-age=604800"
        return resp
