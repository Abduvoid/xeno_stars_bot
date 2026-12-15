"""Bot look & feel: which Telegram premium (custom) emoji and stickers the bot uses, per named slot.

Stored as one JSON row in SystemSetting so the superadmin can change it from the bot (/theme) without a deploy.
Custom emoji ids and sticker file_ids are public identifiers, not secrets, so the bot reads them unauthenticated.
"""
import json
import re

from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users.permissions import IsSuperAdmin
from apps.wallet.errors import ServiceError
from . import store
from .models import SystemSetting

KEY = "bot_theme"
# slot -> plain-emoji fallback (also what the bot shows when no premium emoji is set). Keep in sync with bot/services/theme.py
EMOJI_SLOTS = {
    "brand": "✨", "star": "⭐", "gift": "🎁", "premium": "💎", "wallet": "💰", "topup": "➕", "profile": "👤",
    "orders": "📦", "top": "🏆", "channel": "📢", "help": "💬", "app": "🌐", "home": "🏠", "back": "⬅️",
    "ok": "✅", "cancel": "✖️", "card": "💳", "copy": "📋", "receipt": "🧾", "clock": "⏳", "fire": "🔥",
    "warn": "⚠️", "user": "🙋", "money": "💸", "min": "⬇️", "max": "⬆️", "rate": "💱", "search": "🔎",
    "bank": "🏦", "note": "📝", "no": "❌", "ban": "🚫", "work": "🛠",
    "palette": "🎨", "inbox": "📥", "broom": "🧹",
    "gold": "🥇", "silver": "🥈", "bronze": "🥉", "medal": "🏅", "crown": "👑", "chart": "📊", "rocket": "🚀", "phone": "📱", "invite": "👥",
}
STICKER_SLOTS = ("welcome", "order_done", "deposit_done")
_EMOJI_ID = re.compile(r"^\d{1,25}$")
_FILE_ID = re.compile(r"^[A-Za-z0-9_-]{10,200}$")


def emoji(slot: str) -> str:
    """Slot as HTML for backend-sent messages: premium <tg-emoji> if the admin set one, else the plain emoji.
    telegram.send_message falls back to plain text if Telegram refuses custom emoji."""
    fb = EMOJI_SLOTS[slot]
    try:
        cid = get_theme()["emoji"].get(slot)
    except Exception:  # theme must never block a notification
        cid = None
    return f'<tg-emoji emoji-id="{cid}">{fb}</tg-emoji>' if cid else fb


def get_theme() -> dict:
    row = SystemSetting.objects.filter(key=KEY).first()
    data = json.loads(row.value) if row else {}
    return {"emoji": dict(data.get("emoji", {})), "stickers": dict(data.get("stickers", {}))}


def update_theme(patch: dict) -> dict:
    """Merge `patch`; an empty string removes a slot. Unknown slots or malformed ids are refused."""
    if not isinstance(patch, dict) or not patch or set(patch) - {"emoji", "stickers"}:
        raise ServiceError("Expected {'emoji': {...}, 'stickers': {...}}", "invalid_theme")
    theme = get_theme()
    for section, slots, pattern in (("emoji", EMOJI_SLOTS, _EMOJI_ID), ("stickers", STICKER_SLOTS, _FILE_ID)):
        values = patch.get(section, {})
        if not isinstance(values, dict):
            raise ServiceError(f"'{section}' must be an object", "invalid_theme")
        for slot, value in values.items():
            if slot not in slots:
                raise ServiceError(f"Unknown {section} slot: {slot}", "invalid_theme")
            if not isinstance(value, str):
                raise ServiceError(f"{section}.{slot} must be a string", "invalid_theme")
            if value == "":
                theme[section].pop(slot, None)
            elif not pattern.match(value):
                raise ServiceError(f"{section}.{slot} is not a valid id", "invalid_theme")
            else:
                theme[section][slot] = value
    SystemSetting.objects.update_or_create(key=KEY, defaults={"value": json.dumps(theme)})
    return theme


class PublicThemeView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []  # every app start reads this; users behind one mobile IP would lock each other out

    def get(self, request):
        return Response({**get_theme(), "slots": {"emoji": EMOJI_SLOTS, "stickers": list(STICKER_SLOTS)}})


class AdminThemeView(APIView):
    permission_classes = [IsSuperAdmin]

    def put(self, request):
        theme = update_theme(request.data)
        store.audit(request.user, "theme.update", **{k: sorted(v) for k, v in request.data.items() if isinstance(v, dict)})
        return Response(theme)
