"""Mini App premium emoji: fetched via the documented Bot API, cached, served only for ids in the theme."""
import gzip
import json

import pytest
from rest_framework.test import APIClient

from apps.dashboard import emoji_files
from apps.dashboard.theme import update_theme


class _Resp:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        pass


@pytest.fixture
def tg(monkeypatch, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.BOT_TOKEN = "123:abc"
    calls = []
    sticker = {"file_id": "F1", "is_animated": True, "is_video": False}

    def call_api(method, payload):
        calls.append(method)
        if method == "getCustomEmojiStickers":
            return [sticker] if payload["custom_emoji_ids"] == ["5368324170671202286"] else []
        return {"file_path": "stickers/x.tgs", "file_size": 1000}

    monkeypatch.setattr(emoji_files.telegram, "call_api", call_api)
    monkeypatch.setattr(emoji_files.httpx, "get", lambda url, timeout: _Resp(gzip.compress(json.dumps({"v": "5.5"}).encode())))
    return {"calls": calls, "sticker": sticker}


def test_animated_emoji_served_as_lottie_and_cached(db, tg):
    update_theme({"emoji": {"star": "5368324170671202286"}})
    c = APIClient()
    r = c.get("/api/public/emoji/5368324170671202286/")
    assert r.status_code == 200 and r["Content-Type"] == "application/json"
    assert json.loads(b"".join(r.streaming_content)) == {"v": "5.5"}
    n = len(tg["calls"])
    assert c.get("/api/public/emoji/5368324170671202286/").status_code == 200
    assert len(tg["calls"]) == n  # second time from the cache


def test_video_emoji(db, tg):
    tg["sticker"].update(is_animated=False, is_video=True)
    update_theme({"emoji": {"gift": "5368324170671202286"}})
    assert APIClient().get("/api/public/emoji/5368324170671202286/")["Content-Type"] == "video/webm"


def test_only_theme_ids_are_served(db, tg):
    assert APIClient().get("/api/public/emoji/5368324170671202286/").status_code == 404
    assert tg["calls"] == []  # never asked Telegram for an id the admin did not choose


def test_telegram_failure_is_404(db, tg):
    update_theme({"emoji": {"star": "1111"}})  # Telegram returns no sticker for it
    assert APIClient().get("/api/public/emoji/1111/").status_code == 404
