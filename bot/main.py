import asyncio
import logging

from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramAPIError, TelegramNetworkError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import MenuButtonWebApp, WebAppInfo

from bot.config import load_config
from bot.handlers import admin, common, shop, wallet
from bot.middlewares.throttle import ThrottleMiddleware
from bot.services.api import ApiClient
from bot.services.theme import ThemeFallback, theme


class ThemeRefresh(BaseMiddleware):
    """Keeps the admin's premium emoji choice fresh (cached ~60 s, so this is usually a no-op)."""

    def __init__(self, api):
        self.api = api

    async def __call__(self, handler, event, data):
        await theme.refresh(self.api)
        return await handler(event, data)


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config()
    if cfg.redis_url:
        from aiogram.fsm.storage.redis import RedisStorage
        storage = RedisStorage.from_url(cfg.redis_url)
    else:
        storage = MemoryStorage()
    # HTML everywhere: premium emoji are <tg-emoji> tags. Every user-supplied value is escape()d before use.
    bot = Bot(cfg.bot_token, default=DefaultBotProperties(parse_mode="HTML", link_preview_is_disabled=True))
    bot.session.middleware(ThemeFallback())
    api = ApiClient(cfg.backend_url, cfg.bot_api_secret)
    await theme.refresh(api, force=True)
    dp = Dispatcher(storage=storage)
    dp.update.outer_middleware(ThrottleMiddleware())
    dp.update.outer_middleware(ThemeRefresh(api))
    # Navigation first: "Menyu" or /start typed mid-flow must not be taken as a username/amount.
    dp.include_routers(common.setup(cfg, api), admin.setup(cfg, api), wallet.setup(cfg, api), shop.setup(cfg, api))
    if cfg.webapp_url.startswith("https://"):
        # Cosmetic: a network blip here must not keep the bot down (polling has its own retry loop).
        for attempt in range(5):
            try:
                button = MenuButtonWebApp(text="XENO STARS", web_app=WebAppInfo(url=cfg.webapp_url))
                await bot.set_chat_menu_button(menu_button=button)
                if cfg.admin_id:  # a chat-specific button overrides the default: keep the admin's in step too
                    await bot.set_chat_menu_button(chat_id=cfg.admin_id, menu_button=button)
                break
            except (TelegramNetworkError, TelegramAPIError) as e:
                logging.warning("menu button not set (attempt %s): %s", attempt + 1, e)
                await asyncio.sleep(2 * (attempt + 1))
    try:
        await dp.start_polling(bot)
    finally:
        await api.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
