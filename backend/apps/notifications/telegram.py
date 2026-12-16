"""Minimal client for the documented Telegram Bot API. The bot token is never logged or returned."""
import re

import httpx
from django.conf import settings


class TelegramError(Exception):
    def __init__(self, message, permanent=False, retry_after=None):
        super().__init__(message)
        self.permanent, self.retry_after = permanent, retry_after


def call_api(method: str, payload: dict, files: dict | None = None):
    token = settings.BOT_TOKEN
    if not token:
        raise TelegramError("BOT_TOKEN not configured", permanent=True)
    try:
        body = {"data": payload, "files": files, "timeout": 60} if files else {"json": payload, "timeout": 10}
        r = httpx.post(f"https://api.telegram.org/bot{token}/{method}", **body)
        data = r.json()
    except (httpx.HTTPError, ValueError):
        raise TelegramError("telegram unreachable")  # never include the URL: it contains the token
    if data.get("ok"):
        return data["result"]
    code = data.get("error_code", 0)
    raise TelegramError(f"{code}: {data.get('description', '')}"[:200],
                        permanent=code in (400, 401, 403, 404),
                        retry_after=(data.get("parameters") or {}).get("retry_after"))


_TG_EMOJI = re.compile(r'<tg-emoji emoji-id="\d+">(.*?)</tg-emoji>', re.S)


def send_message(chat_id: int, text: str):
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    try:
        return call_api("sendMessage", payload)
    except TelegramError as e:
        # Premium emoji refused (owner's Premium lapsed, emoji pack gone...): send the plain emoji instead.
        if not e.permanent or not str(e).startswith("400") or not _TG_EMOJI.search(text):
            raise
        return call_api("sendMessage", {**payload, "text": _TG_EMOJI.sub(lambda m: m.group(1), text)})


def send_photo(chat_id: int, path, caption: str):
    payload = {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}
    files = {"photo": (path.name, path.read_bytes())}
    try:
        return call_api("sendPhoto", payload, files)
    except TelegramError as e:
        if not e.permanent or not str(e).startswith("400") or not _TG_EMOJI.search(caption):
            raise
        return call_api("sendPhoto", {**payload, "caption": _TG_EMOJI.sub(lambda m: m.group(1), caption)}, files)
