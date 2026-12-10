"""Premium emoji in the bot: used when configured, plain when not, and a Telegram refusal never loses a message."""
import asyncio

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendMessage
from aiogram.types import InlineKeyboardMarkup

from bot.services.theme import ThemeFallback, plain_html, theme

EID = "5368324170671202286"


@pytest.fixture(autouse=True)
def _reset_theme():
    theme.set({}); theme.disabled_until = 0
    yield
    theme.set({}); theme.disabled_until = 0


def test_plain_when_not_configured():
    assert theme.e("star") == "⭐"
    b = theme.btn("star", "Stars olish", "success", callback_data="x")
    assert b.text == "⭐ Stars olish" and b.icon_custom_emoji_id is None and b.style == "success"


def test_premium_when_configured():
    theme.set({"emoji": {"star": EID}})
    assert theme.e("star") == f'<tg-emoji emoji-id="{EID}">⭐</tg-emoji>'
    b = theme.btn("star", "Stars olish", callback_data="x")
    assert b.text == "Stars olish" and b.icon_custom_emoji_id == EID


def test_plain_html_strips_only_tags():
    assert plain_html(f'a <tg-emoji emoji-id="{EID}">⭐</tg-emoji> <b>b</b>') == "a ⭐ <b>b</b>"


def test_fallback_retries_plain_and_cools_down():
    theme.set({"emoji": {"star": EID}})
    method = SendMessage(chat_id=1, text=f"hi {theme.e('star')}", reply_markup=InlineKeyboardMarkup(
        inline_keyboard=[[theme.btn("star", "Stars", callback_data="x")]]))
    sent = []

    async def make_request(bot, m):
        sent.append(m)
        if "<tg-emoji" in m.text:
            raise TelegramBadRequest(method=m, message="Bad Request: custom emoji not allowed")
        return "ok"

    assert asyncio.run(ThemeFallback()(make_request, None, method)) == "ok"
    retry = sent[-1]
    assert retry.text == "hi ⭐"
    btn = retry.reply_markup.inline_keyboard[0][0]
    assert btn.icon_custom_emoji_id is None and btn.text == "⭐ Stars"
    assert not theme.premium_on and theme.e("star") == "⭐"  # plain for the cooldown period


def test_fallback_reraises_unrelated_errors():
    method = SendMessage(chat_id=1, text="plain")

    async def make_request(bot, m):
        raise TelegramBadRequest(method=m, message="Bad Request: chat not found")

    with pytest.raises(TelegramBadRequest):
        asyncio.run(ThemeFallback()(make_request, None, method))


def test_ordinary_error_on_a_premium_message_keeps_premium_on():
    """'message is not modified' (double tap on a button) must not switch premium emoji off for everyone."""
    theme.set({"emoji": {"star": EID}})
    method = SendMessage(chat_id=1, text=f"hi {theme.e('star')}", reply_markup=InlineKeyboardMarkup(
        inline_keyboard=[[theme.btn("star", "Stars", callback_data="x")]]))

    async def make_request(bot, m):
        raise TelegramBadRequest(method=m, message="Bad Request: message is not modified")

    with pytest.raises(TelegramBadRequest):
        asyncio.run(ThemeFallback()(make_request, None, method))
    assert theme.premium_on and "<tg-emoji" in theme.e("star")