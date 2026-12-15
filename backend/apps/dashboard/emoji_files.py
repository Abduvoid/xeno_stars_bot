"""Premium (custom) emoji for the Mini App.

A web page cannot render <tg-emoji>, so the backend fetches the emoji's sticker file through the documented
Bot API (getCustomEmojiStickers -> getFile -> file download) and serves it from a local cache:
  .tgs (animated, gzipped Lottie) -> served as Lottie JSON
  .webm (video emoji)             -> served as is
  .webp (static)                  -> served as is
Only ids that are currently set in the admin's theme are served, so the endpoint cannot be used to make the
server fetch arbitrary files.
"""
import gzip
import logging
from pathlib import Path

import httpx
from django.conf import settings
from django.http import FileResponse, Http404
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.notifications import telegram
from .theme import get_theme

log = logging.getLogger(__name__)
TYPES = {".json": "application/json", ".webm": "video/webm", ".webp": "image/webp"}
MAX_BYTES = 512 * 1024  # Telegram's limits for custom emoji files are far below this


def cache_dir() -> Path:
    d = Path(settings.MEDIA_ROOT) / "emoji"
    d.mkdir(parents=True, exist_ok=True)
    return d


def cached(emoji_id: str) -> Path | None:
    return next((p for p in (cache_dir() / f"{emoji_id}{ext}" for ext in TYPES) if p.exists()), None)


def fetch(emoji_id: str) -> Path:
    """Download one custom emoji into the cache. Raises telegram.TelegramError / httpx.HTTPError / ValueError."""
    stickers = telegram.call_api("getCustomEmojiStickers", {"custom_emoji_ids": [emoji_id]})
    if not stickers:
        raise ValueError("unknown custom emoji")
    s = stickers[0]
    f = telegram.call_api("getFile", {"file_id": s["file_id"]})
    if (f.get("file_size") or 0) > MAX_BYTES:
        raise ValueError("emoji file too large")
    r = httpx.get(f"https://api.telegram.org/file/bot{settings.BOT_TOKEN}/{f['file_path']}", timeout=15)
    r.raise_for_status()
    data = r.content[:MAX_BYTES + 1]
    if len(data) > MAX_BYTES:
        raise ValueError("emoji file too large")
    if s.get("is_animated"):
        data, ext = gzip.decompress(data)[:4 * MAX_BYTES], ".json"
    elif s.get("is_video"):
        ext = ".webm"
    else:
        ext = ".webp"
    path = cache_dir() / f"{emoji_id}{ext}"
    tmp = path.with_suffix(ext + ".part")
    tmp.write_bytes(data)
    tmp.replace(path)
    return path


class EmojiFileView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []  # one request per theme emoji on the first visit; only theme ids are served

    def get(self, request, emoji_id):
        if emoji_id not in set(get_theme()["emoji"].values()):
            raise Http404
        path = cached(emoji_id)
        if path is None:
            try:
                path = fetch(emoji_id)
            except Exception:  # never leak the token-bearing URL
                log.warning("custom emoji %s could not be fetched", emoji_id)
                raise Http404
        resp = FileResponse(path.open("rb"), content_type=TYPES[path.suffix])
        resp["Cache-Control"] = "public, max-age=604800, immutable"  # an emoji id never changes its file
        return resp
