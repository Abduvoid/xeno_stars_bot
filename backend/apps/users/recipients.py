"""Recipient validation + best-effort lookup via the documented Bot API getChat and t.me page.

getChat on @username is only guaranteed for public channels/groups; for ordinary users it normally reports
'not found'. That is expected; we fall back to the public t.me page for such users.
Avatar photos are proxied through /api/public/avatar/<username>/ so the bot token is never exposed."""
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from django.conf import settings
from django.core.cache import cache

from apps.notifications import telegram

log = logging.getLogger(__name__)
USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{4,31}$")
AVATAR_MAX_AGE = 86400  # 1 day
# The avatar cache only grows: the public lookup stores a picture for any username it is asked about.
# An avatar still in use is re-downloaded at least every AVATAR_MAX_AGE, so one untouched for this long is not.
AVATAR_KEEP_SECONDS = 3 * 86400
AVATAR_DIR_CAP = 200 * 1024 * 1024  # hard ceiling (bytes) on avatars/, whatever their age
_TME_UA = {"User-Agent": "Mozilla/5.0 (compatible)"}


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


def prune_avatars(now: float | None = None) -> int:
    """Delete cached avatars not refreshed for AVATAR_KEEP_SECONDS, then the oldest while avatars/ is over
    AVATAR_DIR_CAP. A deleted avatar is fetched again on the next lookup. Touches nothing outside avatars/:
    receipts and delivery proofs are records, not a cache. Returns how many files were removed."""
    now = time.time() if now is None else now
    files = []
    for p in _avatar_dir().iterdir():
        try:
            st = p.stat()
        except FileNotFoundError:  # replaced or removed meanwhile
            continue
        if p.is_file():
            files.append((st.st_mtime, st.st_size, p))
    files.sort(key=lambda f: f[0])  # oldest first
    total = sum(size for _, size, _ in files)
    removed = 0
    for mtime, size, p in files:
        if now - mtime <= AVATAR_KEEP_SECONDS and total <= AVATAR_DIR_CAP:
            break  # everything after this one is newer, and the folder is within the cap
        p.unlink(missing_ok=True)
        total -= size
        removed += 1
    return removed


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


def _lookup_by_tid(telegram_id: int, username: str) -> str:
    """Get avatar via getUserProfilePhotos using the user's telegram_id.
    Works for any user who has interacted with the bot, regardless of privacy settings."""
    path = _avatar_dir() / f"{username.lower()}.jpg"
    if path.exists() and time.time() - path.stat().st_mtime < AVATAR_MAX_AGE:
        return f"/api/public/avatar/{username.lower()}/"
    try:
        res = telegram.call_api("getUserProfilePhotos", {"user_id": telegram_id, "limit": 1})
        photos = res.get("photos", [])
        if not photos:
            return ""
        # photos[0] is a list of PhotoSize objects; use the last (largest)
        fid = photos[0][-1]["file_id"]
        return f"/api/public/avatar/{username.lower()}/" if _fetch_avatar(username, fid) else ""
    except Exception:
        log.debug("getUserProfilePhotos failed for tid=%s", telegram_id)
        return ""


def _tme_lookup(username: str) -> tuple[str, str]:
    """Fetch display_name and photo_url from the public https://t.me/{username} page.

    Works for any user with a public username, even when getChat returns 'not found'.
    Returns ("", "") on failure. Photo is downloaded, cached, and served from /api/public/avatar/."""
    path = _avatar_dir() / f"{username.lower()}.jpg"
    cached_photo = (
        f"/api/public/avatar/{username.lower()}/"
        if path.exists() and time.time() - path.stat().st_mtime < AVATAR_MAX_AGE
        else ""
    )
    try:
        r = httpx.get(f"https://t.me/{username}", timeout=6, headers=_TME_UA, follow_redirects=True)
        r.raise_for_status()
        html = r.text

        # Display name: og:title; skip generic "Telegram: Contact @…" pages (user not found)
        name = ""
        m = re.search(r'<meta\s+property="og:title"\s+content="([^"<]+)"', html)
        if m:
            raw = m.group(1).strip()
            if not raw.startswith("Telegram:"):
                name = raw

        # Photo: og:image; skip the generic Telegram logo
        photo_url = cached_photo
        if not cached_photo:
            mi = re.search(r'<meta\s+property="og:image"\s+content="([^"<]+)"', html)
            if mi:
                img_url = mi.group(1)
                if "t_logo" not in img_url and "telegram.org/img" not in img_url:
                    ir = httpx.get(img_url, timeout=6)
                    ir.raise_for_status()
                    tmp = path.with_suffix(".part")
                    tmp.write_bytes(ir.content)
                    tmp.replace(path)
                    photo_url = f"/api/public/avatar/{username.lower()}/"

        return name, photo_url
    except Exception:
        log.debug("t.me lookup failed for %s", username)
        return "", cached_photo


def quick_lookup(raw: str) -> tuple[str, str]:
    """Fast name + photo lookup without getChat (no Bot API call, no verification).
    Used for typing previews. Returns (display_name, photo_url); either may be "".
    DB users → getUserProfilePhotos first, then t.me fallback; others → t.me only."""
    u = normalize(raw)
    if not u:
        return "", ""
    from apps.users.models import User as _User  # noqa: PLC0415
    db_user = _User.objects.filter(tg_username__iexact=u).first()
    if db_user:
        name = db_user.first_name or u
        photo = _lookup_by_tid(db_user.telegram_id, u)
        if photo:
            return name, photo
        # getUserProfilePhotos returned nothing (privacy settings); fall back to t.me
        tme_name, tme_photo = _tme_lookup(u)
        return tme_name or name, tme_photo
    return _tme_lookup(u)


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

    # ── Fast path: user is already in our bot's database (they have used the bot) ──
    # Circular import avoided via local import; models don't import recipients.
    from apps.users.models import User as _User  # noqa: PLC0415
    db_user = _User.objects.filter(tg_username__iexact=u).first()
    if db_user:
        name = db_user.first_name or u
        photo = _lookup_by_tid(db_user.telegram_id, u)
        if not photo:
            # getUserProfilePhotos returned nothing; fall back to t.me public page
            _, photo = _tme_lookup(u)
        r = Recipient(u, "verified", display_name=name, photo_url=photo)
        cache.set(key, r, 300)
        return r

    # ── Slow path: external lookups for users not yet in our database ──
    # Run getChat and t.me lookup in parallel to minimise latency.
    with ThreadPoolExecutor(max_workers=2) as pool:
        chat_fut = pool.submit(telegram.call_api, "getChat", {"chat_id": f"@{u}"})
        tme_fut  = pool.submit(_tme_lookup, u)
        tme_name, tme_photo = tme_fut.result()
        chat_exc  = None
        chat_data = None
        try:
            chat_data = chat_fut.result()
        except telegram.TelegramError as exc:
            chat_exc = exc

    if chat_exc is not None:
        # getChat failed; use t.me result to decide state
        if tme_name:
            # t.me confirms this person has a public profile → treat as verified
            r = Recipient(u, "verified", display_name=tme_name, photo_url=tme_photo)
        else:
            r = Recipient(u, "unverified",
                          message="Foydalanuvchini tekshirib bo'lmadi. Username to'g'riligini o'zingiz tasdiqlang.")
            if not chat_exc.permanent:
                return r  # transient error: do not cache
    elif chat_data.get("type") != "private":
        r = Recipient(u, "invalid", message="Bu username foydalanuvchiga emas, kanal/guruhga tegishli.")
    else:
        # Bot API verified; prefer its name but fall back to t.me name when empty
        name = " ".join(filter(None, [chat_data.get("first_name"), chat_data.get("last_name")])) or tme_name
        # Prefer Bot API avatar; fall back to t.me photo
        photo_url = tme_photo
        if (ph := chat_data.get("photo")) and (fid := ph.get("small_file_id")):
            if _fetch_avatar(u, fid):
                photo_url = f"/api/public/avatar/{u.lower()}/"
        r = Recipient(u, "verified", display_name=name, photo_url=photo_url)

    cache.set(key, r, 300)
    return r
