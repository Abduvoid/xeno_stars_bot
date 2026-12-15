"""Premium (custom) emoji and stickers, chosen by the admin with /theme and stored in the backend.

Telegram lets a bot use custom emoji only while its owner has Telegram Premium (or the bot owns a Fragment
username). If Telegram ever rejects them, `ThemeFallback` resends the same request with plain emoji, so a lapsed
subscription degrades the look but never loses a message.
"""
import logging
import re
import time
from html import escape

from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import InlineKeyboardButton, KeyboardButton

log = logging.getLogger(__name__)

# slot -> plain fallback. Keep in sync with backend apps/dashboard/theme.py
SLOTS = {
    "brand": "✨", "star": "⭐", "gift": "🎁", "premium": "💎", "wallet": "💰", "topup": "➕", "profile": "👤",
    "orders": "📦", "top": "🏆", "channel": "📢", "help": "💬", "app": "🌐", "home": "🏠", "back": "⬅️",
    "ok": "✅", "cancel": "✖️", "card": "💳", "copy": "📋", "receipt": "🧾", "clock": "⏳", "fire": "🔥",
    "warn": "⚠️", "user": "🙋", "money": "💸", "min": "⬇️", "max": "⬆️", "rate": "💱", "search": "🔎",
    "bank": "🏦", "note": "📝", "no": "❌", "ban": "🚫", "work": "🛠",
    "palette": "🎨", "inbox": "📥", "broom": "🧹",
    "gold": "🥇", "silver": "🥈", "bronze": "🥉", "medal": "🏅", "crown": "👑", "chart": "📊", "rocket": "🚀", "phone": "📱", "invite": "👥",
}
SLOT_LABELS = {
    "brand": "Brend / sarlavha", "star": "Stars", "gift": "Gift", "premium": "Premium", "wallet": "Balans",
    "topup": "To'ldirish", "profile": "Profil", "orders": "Buyurtmalar", "top": "Reyting", "channel": "Kanal",
    "help": "Yordam", "app": "Ilova", "home": "Menyu", "back": "Orqaga", "ok": "Tasdiq", "cancel": "Bekor",
    "card": "Karta", "copy": "Nusxa", "receipt": "Chek", "clock": "Kutish", "fire": "Olov", "warn": "Ogohlantirish",
    "user": "Salom", "money": "Pul", "min": "Minimal", "max": "Maksimal", "rate": "Kurs", "search": "Qidiruv",
    "bank": "Bank", "note": "Izoh", "no": "Rad etildi", "ban": "Bekor qilingan", "work": "Jarayonda",
    "palette": "Dizayn", "inbox": "Hammasi birda", "broom": "Tozalash",
    "gold": "1-o'rin", "silver": "2-o'rin", "bronze": "3-o'rin", "medal": "Reyting o'rni", "crown": "Toj",
    "chart": "Statistika", "rocket": "Raketa", "phone": "Telefon raqam", "invite": "Referal",
}
STICKER_SLOTS = {"welcome": "Salomlashuv", "order_done": "Buyurtma qabul qilindi", "deposit_done": "Balans to'ldi"}


class Theme:
    TTL = 60

    def __init__(self):
        self.emoji: dict[str, str] = {}
        self.stickers: dict[str, str] = {}
        self._loaded_at = 0.0
        self.disabled_until = 0.0  # set when Telegram refuses custom emoji

    @property
    def premium_on(self) -> bool:
        return time.time() >= self.disabled_until

    def set(self, data: dict):
        self.emoji = dict(data.get("emoji") or {})
        self.stickers = dict(data.get("stickers") or {})
        self._loaded_at = time.time()

    async def refresh(self, api, force=False):
        if not force and time.time() - self._loaded_at < self.TTL:
            return
        try:
            self.set(await api.theme())
        except Exception:  # keep the last known theme; plain emoji if none
            self._loaded_at = time.time()
            log.warning("theme refresh failed; keeping previous theme")

    def _id(self, slot: str) -> str | None:
        return self.emoji.get(slot) if self.premium_on else None

    def e(self, slot: str) -> str:
        """Emoji for HTML text: animated premium emoji when configured, plain otherwise."""
        fb = SLOTS[slot]
        cid = self._id(slot)
        return f'<tg-emoji emoji-id="{cid}">{fb}</tg-emoji>' if cid else fb

    def btn(self, slot: str | None, text: str, style: str | None = None, **kw) -> InlineKeyboardButton:
        """Inline button with a premium icon (or the plain emoji in front of the text) and an optional colour:
        style = 'primary' (blue) | 'success' (green) | 'danger' (red)."""
        cid = self._id(slot) if slot else None
        label = text if (cid or not slot) else f"{SLOTS[slot]} {text}"
        return InlineKeyboardButton(text=label, icon_custom_emoji_id=cid, style=style, **kw)

    def kbtn(self, slot: str | None, text: str, style: str | None = None, **kw) -> KeyboardButton:
        cid = self._id(slot) if slot else None
        label = text if (cid or not slot) else f"{SLOTS[slot]} {text}"
        return KeyboardButton(text=label, icon_custom_emoji_id=cid, style=style, **kw)

    def fallback_for(self, emoji_id: str) -> str:
        for slot, cid in self.emoji.items():
            if cid == emoji_id:
                return SLOTS.get(slot, "")
        return ""


theme = Theme()
E = theme.e  # short alias for texts

_EMOJI_ERR = re.compile(r"emoji|icon|entit|can't parse|premium", re.I)
_TG_EMOJI = re.compile(r'<tg-emoji emoji-id="\d+">(.*?)</tg-emoji>', re.S)


def plain_html(text: str) -> str:
    return _TG_EMOJI.sub(r"\1", text)


def _strip_markup(markup):
    """Copy of a keyboard with premium icons replaced by their plain emoji. Returns (markup, changed)."""
    rows = getattr(markup, "inline_keyboard", None) or getattr(markup, "keyboard", None)
    if not rows:
        return markup, False
    changed = False
    new_rows = []
    for row in rows:
        new_row = []
        for b in row:
            if getattr(b, "icon_custom_emoji_id", None):
                fb = theme.fallback_for(b.icon_custom_emoji_id)
                b = b.model_copy(update={"icon_custom_emoji_id": None, "text": f"{fb} {b.text}".strip()})
                changed = True
            new_row.append(b)
        new_rows.append(new_row)
    field = "inline_keyboard" if getattr(markup, "inline_keyboard", None) else "keyboard"
    return markup.model_copy(update={field: new_rows}), changed


class ThemeFallback(BaseRequestMiddleware):
    """If Telegram rejects a request that carries custom emoji, switch premium off for a while and retry plain."""

    COOLDOWN = 600

    async def __call__(self, make_request, bot, method):
        try:
            return await make_request(bot, method)
        except TelegramBadRequest as err:
            # Only emoji-related refusals switch premium off. Ordinary errors ("message is not modified",
            # "query is too old", ...) used to disable premium emoji for 10 minutes for everyone.
            if not _EMOJI_ERR.search(err.message or ""):
                raise
            updates, changed = {}, False
            for field in ("text", "caption"):
                v = getattr(method, field, None)
                if isinstance(v, str) and "<tg-emoji" in v:
                    updates[field] = plain_html(v); changed = True
            if getattr(method, "reply_markup", None) is not None:
                markup, m_changed = _strip_markup(method.reply_markup)
                if m_changed:
                    updates["reply_markup"] = markup; changed = True
            if not changed:
                raise
            theme.disabled_until = time.time() + self.COOLDOWN
            log.warning("Telegram refused premium emoji (%s); plain emoji for %ss", err.message, self.COOLDOWN)
            return await make_request(bot, method.model_copy(update=updates))


def h(text) -> str:
    return escape(str(text))
