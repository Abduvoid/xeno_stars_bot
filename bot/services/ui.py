"""Show a screen: edit the menu message in place when the user tapped a button, otherwise send a new one."""
import logging

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, Message

log = logging.getLogger(__name__)


async def show(event: Message | CallbackQuery, text: str, markup=None):
    if isinstance(event, CallbackQuery):
        msg = event.message
        if msg is not None and msg.text is not None:  # stickers/photos cannot become text: send a new message
            try:
                return await msg.edit_text(text, reply_markup=markup, parse_mode="HTML", disable_web_page_preview=True)
            except TelegramBadRequest as e:
                if "not modified" in e.message:
                    return msg
                log.info("edit failed (%s); sending a new message", e.message)
        return await event.bot.send_message(event.from_user.id, text, reply_markup=markup, parse_mode="HTML",
                                            disable_web_page_preview=True)
    return await event.answer(text, reply_markup=markup, parse_mode="HTML", disable_web_page_preview=True)
