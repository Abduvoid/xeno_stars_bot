import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

from bot.keyboards import main as kb
from bot.services import texts
from bot.services.api import ApiError
from bot.services.theme import E, theme
from bot.services.ui import show

log = logging.getLogger(__name__)
router = Router(name="common")


async def _drop_reply_keyboard(m: Message):
    """Older versions pinned a reply keyboard (Menyu/Ilova). Remove it without leaving a message behind."""
    try:
        tmp = await m.answer("…", reply_markup=ReplyKeyboardRemove())
        await tmp.delete()
    except Exception:
        log.warning("could not remove the old reply keyboard")


def setup(cfg, api):
    async def home(event, state: FSMContext | None = None):
        if state is not None:
            await state.clear()
        user = event.from_user
        try:
            s = await api.public_settings()
            w = await api.call(user, "GET", "/api/wallet/")
        except ApiError as e:
            return await show(event, texts.error_text(e.code))
        if isinstance(event, Message):  # e.g. "Menyu" pressed on the old reply keyboard: take that keyboard away
            await _drop_reply_keyboard(event)
        await show(event, texts.home_text(user, w["balance"], s), kb.home_kb(cfg.webapp_url, s.get("channel_url")))

    @router.message(F.contact)
    async def got_contact(m: Message, state: FSMContext):
        """Never asked for; if someone sends their OWN contact anyway, keep the number for the admin."""
        if m.contact.user_id != m.from_user.id:  # someone else's card: not this account's number
            return await home(m, state)
        try:
            await api.save_phone(m.from_user, m.contact.phone_number)
        except ApiError as e:
            return await m.answer(texts.error_text(e.code), parse_mode="HTML")
        await home(m, state)

    @router.message(CommandStart())
    async def start(m: Message, state: FSMContext, command: CommandObject):
        await state.clear()
        ref = (command.args or "").strip()
        try:
            if ref.startswith("ref_"):
                await api.start_with_ref(m.from_user, ref)
            else:
                await api.token_for(m.from_user)  # registers the user on first contact
        except ApiError as e:
            return await m.answer(texts.error_text(e.code), parse_mode="HTML")
        await home(m)

    @router.message(F.text.endswith(kb.B_MENU))
    @router.message(Command("menu"))
    async def menu_text(m: Message, state: FSMContext):
        await home(m, state)

    @router.callback_query(F.data == "home")
    async def menu_cb(c: CallbackQuery, state: FSMContext):
        await c.answer()
        await home(c, state)

    @router.callback_query(F.data == "cancel")
    async def cancel(c: CallbackQuery, state: FSMContext):
        await c.answer("Bekor qilindi")
        await home(c, state)

    async def profile(event):
        try:
            w = await api.call(event.from_user, "GET", "/api/wallet/")
            p = await api.call(event.from_user, "GET", "/api/user/profile/")
        except ApiError as e:
            return await show(event, texts.error_text(e.code), kb.back_kb())
        await show(event, texts.profile_text(p, w), kb.profile_kb())

    async def help_(event):
        try:
            s = await api.public_settings()
        except ApiError as e:
            return await show(event, texts.error_text(e.code), kb.back_kb())
        await show(event, texts.help_text(s), kb.help_kb(s["admin_username"]))

    async def top(event):
        try:
            data = await api.call(event.from_user, "GET", "/api/leaderboard/")
        except ApiError as e:
            return await show(event, texts.error_text(e.code), kb.back_kb())
        await show(event, texts.top_text(data), kb.section_kb(cfg.webapp_url, "/top"))

    async def app(event):
        if not kb.webapp_info(cfg.webapp_url):
            return await show(event, "Ilova manzili (HTTPS) hali sozlanmagan.", kb.back_kb())
        await show(event, f"{E('app')} <b>{texts.BRAND} ilovasi</b>\n\nBarcha xizmatlar bitta qulay oynada.",
                   kb.section_kb(cfg.webapp_url, ""))

    async def channel(event):
        try:
            url = (await api.public_settings()).get("channel_url")
        except ApiError as e:
            return await show(event, texts.error_text(e.code), kb.back_kb())
        if not url:
            return await show(event, "Buyurtmalar kanali hali sozlanmagan.", kb.back_kb())
        from aiogram.types import InlineKeyboardMarkup
        await show(event, f"{E('channel')} <b>Buyurtmalar kanali</b>\n\nBajarilgan buyurtmalar shu yerda e'lon qilinadi.",
                   InlineKeyboardMarkup(inline_keyboard=[[theme.btn("channel", "Kanalni ochish", "primary", url=url)],
                                                         kb.back_row()]))

    async def referral(event):
        try:
            d = await api.call(event.from_user, "GET", "/api/user/referrals/")
        except ApiError as e:
            return await show(event, texts.error_text(e.code), kb.back_kb())
        me = await event.bot.me()
        link = f"https://t.me/{me.username}?start={d['ref_code']}"
        await show(event, texts.referral_text(d, link),
                   kb.referral_kb(link, f"{texts.BRAND} — Stars, Premium va Gift'larni tez va qulay oling!"))

    screens = {"profile": profile, "help": help_, "top": top, "app": app, "channel": channel, "ref": referral}

    @router.callback_query(F.data.in_({f"nav:{k}" for k in screens}))
    async def nav(c: CallbackQuery, state: FSMContext):
        await c.answer()
        await state.clear()
        await screens[c.data[4:]](c)

    @router.message(Command("help"))
    async def help_cmd(m: Message):
        await help_(m)

    @router.message(F.text.in_({k for k, v in kb.LEGACY.items() if v in screens}))
    async def legacy(m: Message, state: FSMContext):
        await state.clear()
        await screens[kb.LEGACY[m.text]](m)

    @router.message(Command("orders"))
    @router.callback_query(F.data == "orders")
    async def orders(e):
        if isinstance(e, CallbackQuery):
            await e.answer()
        try:
            items = await api.call(e.from_user, "GET", "/api/orders/")
        except ApiError as err:
            return await show(e, texts.error_text(err.code), kb.back_kb())
        await show(e, texts.orders_text(items), kb.back_kb())

    @router.callback_query(F.data == "deposits")
    async def deposits(c: CallbackQuery):
        await c.answer()
        try:
            items = await api.call(c.from_user, "GET", "/api/wallet/deposits/")
        except ApiError as e:
            return await show(c, texts.error_text(e.code), kb.back_kb("nav:profile"))
        await show(c, texts.deposits_text(items), kb.back_kb("nav:profile"))

    return router
