"""Recipient validation + best-effort lookup via the documented Bot API getChat.

getChat on @username is only guaranteed for public channels/groups; for ordinary users it normally reports
'not found'. That is expected: such recipients are 'unverified' and the customer must confirm them.
Avatar photos are proxied through /api/public/avatar/<username>/ so the bot token is never exposed."""
import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from django.conf import settings
from django.core.cache import cache

from apps.notifications import telegram

log = logging.getLogger(__name__)
USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{4,31}$")
AVATAR_MAX_AGE = 86400  # 1 day


@dataclass
class Recipient:
    username: str
    state: str  # verified | unverified | invalid
    display_name: str = ""
    message: str = ""
    photo_url: str = field(default="")

    def as_dict(self):
        return {"username": self.username, "state": self.state, "display_name": self.display_name,
                "message": self.message, "photo_url": self.photo_url or None}


def _avatar_dir() -> Path:
    d = Path(settings.MEDIA_ROOT) / "avatars"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _fetch_avatar(username: str, file_id: str) -> bool:
    path = _avatar_dir() / f"{username.lower()}.jpg"
    if path.exists() and time.time() - path.stat().st_mtime < AVATAR_MAX_AGE:
        return True
    try:
        f = telegram.call_api("getFile", {"file_id": file_id})
        r = httpx.get(f"https://api.telegram.org/file/bot{settings.BOT_TOKEN}/{f['file_path']}", timeout=10)
        r.raise_for_status()
        tmp = path.with_suffix(".part")
        tmp.write_bytes(r.content)
        tmp.replace(path)
        return True
    except Exception:
        log.debug("avatar fetch failed for %s", username)
        return False


def normalize(raw: str) -> str | None:
    u = (raw or "").strip()
    for prefix in ("https://t.me/", "@"):
        u = u.removeprefix(prefix)
    return u if USERNAME_RE.match(u) else None


def resolve(raw: str) -> Recipient:
    u = normalize(raw)
    if not u:
        return Recipient(raw or "", "invalid", message="Username formati noto'g'ri (5–32 belgi, harf/raqam/_).")
    key = f"recipient:{u.lower()}"
    if (hit := cache.get(key)) is not None:
        return hit
    try:
        chat = telegram.call_api("getChat", {"chat_id": f"@{u}"})
    except telegram.TelegramError as e:
        r = Recipient(u, "unverified", message="Foydalanuvchini tekshirib bo'lmadi. Username to'g'riligini o'zingiz tasdiqlang.")
        if not e.permanent:
            return r  # transient failure: do not cache
    else:
        if chat.get("type") != "private":
            r = Recipient(u, "invalid", message="Bu username foydalanuvchiga emas, kanal/guruhga tegishli.")
        else:
            name = " ".join(filter(None, [chat.get("first_name"), chat.get("last_name")]))
            photo_url = ""
            if (ph := chat.get("photo")) and (fid := ph.get("small_file_id")):
                if _fetch_avatar(u, fid):
                    photo_url = f"/api/public/avatar/{u.lower()}/"
            r = Recipient(u, "verified", display_name=name, photo_url=photo_url)
    cache.set(key, r, 300)
    return r
