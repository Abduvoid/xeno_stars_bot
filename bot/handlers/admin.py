import asyncio
import logging
import uuid
from html import escape

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, LabeledPrice, Message, PreCheckoutQuery

from bot.keyboards.main import webapp_info

from bot.services import texts
from bot.services.api import ApiError
from bot.services.theme import E, SLOT_LABELS, SLOTS, STICKER_SLOTS, theme
from bot.services.ui import show

log = logging.getLogger(__name__)
router = Router(name="admin")


class AddMoney(StatesGroup):
    user = State()    # waiting for the customer's Telegram ID
    amount = State()  # waiting for the amount (negative = deduct)


MAX_ADJUST = 100_000_000


def _parse_amount(raw: str) -> int | None:
    s = (raw or "").replace(" ", "").replace("_", "").replace(",", "").replace("so'm", "").replace("som", "")
    neg = s.startswith("-")
    s = s.lstrip("+-")
    if not s.isdigit():
        return None
    n = int(s)
    return (-n if neg else n) if 0 < n <= MAX_ADJUST else None


class StarsTopUp(StatesGroup):
    amount = State()  # how many Stars the admin moves onto the bot


BOT_STARS = "botstars"  # invoice payload: the admin funding the bot's own balance (used by sendGift)


class Broadcast(StatesGroup):
    message = State()  # waiting for the message to copy to every user


class ThemeSet(StatesGroup):
    emoji = State()    # waiting for one premium emoji for data["slot"]
    bulk = State()     # waiting for a message with premium emoji in slot order
    sticker = State()  # waiting for a sticker for data["slot"]


def _theme_text() -> str:
    lines = []
    for slot, fb in SLOTS.items():
        mark = theme.e(slot) if slot in theme.emoji else f"{fb} <i>(oddiy)</i>"
        lines.append(f"{mark} {SLOT_LABELS[slot]}")
    premium = "yoqilgan" if theme.premium_on else "vaqtincha o'chiq (Telegram rad etdi)"
    return (E('palette') + " <b>Bot dizayni</b>\n\nPremium emoji: <b>" + premium + "</b>\n\n" + "\n".join(lines)
            + "\n\nBelgini o'zgartirish uchun tugmani bosing va premium emoji yuboring.")


def _theme_kb() -> InlineKeyboardMarkup:
    T = theme
    rows, row = [], []
    for slot in SLOTS:
        row.append(T.btn(slot, SLOT_LABELS[slot], callback_data=f"th:e:{slot}"))
        if len(row) == 3:
            rows.append(row); row = []
    if row:
        rows.append(row)
    rows.append([T.btn("inbox", "Hammasini bitta xabarda", "primary", callback_data="th:bulk")])
    rows.append([T.btn("broom", "Premium emoji'larni tozalash", "danger", callback_data="th:clear")])
    rows.append([T.btn("home", "Menyu", callback_data="home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _custom_ids(m: Message) -> list[str]:
    return [e.custom_emoji_id for e in (m.entities or []) if e.type == "custom_emoji" and e.custom_emoji_id]


def setup(cfg, api):
    is_admin = F.from_user.id == cfg.admin_id

    @router.callback_query(F.data.startswith("dep:"))
    async def review(c: CallbackQuery, bot: Bot):
        # Authorisation: Telegram guarantees from_user; backend additionally requires is_staff.
        if c.from_user.id != cfg.admin_id:
            return await c.answer("Ruxsat yo'q", show_alert=True)
        _, action, dep_id = c.data.split(":", 2)
        try:
            if action == "ok":
                res = await api.call(c.from_user, "POST", f"/api/admin/deposits/{dep_id}/approve/")
            else:
                res = await api.call(c.from_user, "POST", f"/api/admin/deposits/{dep_id}/reject/",
                                     json={"reason": "Rad etildi"})
        except ApiError as e:
            return await c.answer(texts.error_text(e.code), show_alert=True)
        done = action != "ok" or res.get("credited_now")
        await c.answer("Bajarildi" if done else "Avval tasdiqlangan edi")
        suffix = (f"\n\n{E('ok')} <b>TASDIQLANDI</b> · {texts.uzs(res['amount'])}" if action == "ok"
                  else f"\n\n{E('no')} <b>RAD ETILDI</b>")
        try:
            base = c.message.html_text or ""  # keeps the original formatting and premium emoji, already escaped
            if c.message.caption is not None:
                await c.message.edit_caption(caption=base + suffix, reply_markup=None)
            else:
                await c.message.edit_text(base + suffix, reply_markup=None)
        except Exception:
            log.exception("could not edit admin message")
        # The customer is notified once by the backend's notification outbox (approve/reject services).

    # ------------------------------------------------------------------ /admin, /theme (admin only)
    @router.message(Command("admin"), is_admin)
    async def admin_panel(m: Message, state: FSMContext):
        """The only way into the admin panel: a Mini App button that only the admin receives."""
        await state.clear()
        wa = webapp_info(cfg.webapp_url, "/admin")
        if wa is None:
            return await m.answer("Ilova manzili (HTTPS) hali sozlanmagan.")
        await m.answer(f"{E('work')} <b>Admin panel</b>\n\nDepozitlar, buyurtmalar, narxlar, kartalar, foydalanuvchilar "
                       "va statistika.\n\nBot emoji'lari: /theme",
                       reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                           [theme.btn("work", "Admin panelni ochish", "primary", web_app=wa)],
                           [theme.btn("money", "Pul qo'shish", "success", callback_data="adm:add")],
                           [theme.btn("channel", "Hammaga xabar yuborish", callback_data="adm:bc")],
                           [theme.btn("star", "Botga Stars qo'shish", callback_data="adm:stars")]]))

    # ------------------------------------------------------------------ the bot's own Stars (gifts are paid from them)
    @router.callback_query(F.data == "adm:stars", is_admin)
    async def stars_start(c: CallbackQuery, state: FSMContext, bot: Bot):
        await c.answer()
        await state.clear()
        await state.set_state(StarsTopUp.amount)
        have = (await bot.get_my_star_balance()).amount
        await c.message.answer(f"{E('star')} Botdagi Stars: <b>{have}</b>\n\nQancha qo'shamiz? Sonini yuboring "
                               "(masalan <code>100</code>). Stars sizning Telegram hisobingizdan yechiladi.",
                               reply_markup=_cancel_kb())

    @router.message(StateFilter(StarsTopUp.amount), is_admin)
    async def stars_invoice(m: Message, state: FSMContext, bot: Bot):
        n = _parse_amount(m.text)
        if n is None or not 1 <= n <= 10_000:
            return await m.answer("1 dan 10000 gacha son yuboring.", reply_markup=_cancel_kb())
        await state.clear()
        await bot.send_invoice(m.chat.id, title="Bot balansi", description=f"Gift yuborish uchun {n} Stars",
                               payload=BOT_STARS, currency="XTR", prices=[LabeledPrice(label="Stars", amount=n)])

    @router.pre_checkout_query(F.invoice_payload == BOT_STARS)
    async def stars_checkout(q: PreCheckoutQuery):
        ok = q.from_user.id == cfg.admin_id
        await q.answer(ok=ok, error_message=None if ok else "Ruxsat yo'q")

    @router.message(F.successful_payment.invoice_payload == BOT_STARS)
    async def stars_paid(m: Message, bot: Bot):
        have = (await bot.get_my_star_balance()).amount
        await m.answer(f"{E('ok')} Botga <b>{m.successful_payment.total_amount}</b> Stars qo'shildi. "
                       f"Hozir botda: <b>{have}</b>")

    # ------------------------------------------------------------------ manual balance top-up by Telegram ID
    def _cancel_kb():
        return InlineKeyboardMarkup(inline_keyboard=[[theme.btn("cancel", "Bekor qilish", "danger", callback_data="adm:cancel")]])

    # ------------------------------------------------------------------ broadcast to every user
    bc = {"running": False}

    def _shop_kb():
        wa = webapp_info(cfg.webapp_url)
        return InlineKeyboardMarkup(inline_keyboard=[[theme.btn("app", "Do'konni ochish", "primary", web_app=wa)]]) if wa else None

    async def _targets(user) -> list[int]:
        return (await api.call(user, "GET", "/api/admin/broadcast-targets/"))["telegram_ids"]

    @router.callback_query(F.data == "adm:bc", is_admin)
    async def bc_start(c: CallbackQuery, state: FSMContext):
        await c.answer()
        await state.clear()
        await state.set_state(Broadcast.message)
        await c.message.answer(f"{E('channel')} <b>Hammaga xabar</b>\n\nTarqatmoqchi bo'lgan xabaringizni yuboring: matn, "
                               "rasm yoki video. Premium emoji ham ishlatsa bo'ladi.\n\n"
                               "└ Xabar ostiga «Do'konni ochish» tugmasi qo'shiladi.", reply_markup=_cancel_kb())

    @router.message(StateFilter(Broadcast.message), is_admin)
    async def bc_preview(m: Message, state: FSMContext, bot: Bot):
        if m.media_group_id:
            return await m.answer("Albom (bir nechta rasm) yuborib bo'lmaydi. Bitta rasm yoki video yuboring.",
                                  reply_markup=_cancel_kb())
        try:
            n = len(await _targets(m.from_user))
        except ApiError as e:
            return await m.answer(texts.error_text(e.code))
        await state.update_data(src=m.message_id)
        await m.answer("Foydalanuvchilar xabarni shunday ko'radi:")
        await bot.copy_message(m.chat.id, m.chat.id, m.message_id, reply_markup=_shop_kb())
        await m.answer(f"{E('rocket')} Shu xabarni <b>{n}</b> ta foydalanuvchiga yuboraymi?",
                       reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                           [theme.btn("ok", "Ha, yuborish", "success", callback_data="adm:bcgo")],
                           [theme.btn("cancel", "Bekor qilish", "danger", callback_data="adm:cancel")]]))

    @router.callback_query(F.data == "adm:bcgo", is_admin)
    async def bc_go(c: CallbackQuery, state: FSMContext, bot: Bot):
        src = (await state.get_data()).get("src")
        await state.clear()
        if not src:
            return await c.answer("Xabar topilmadi, qaytadan boshlang.", show_alert=True)
        if bc["running"]:
            return await c.answer("Oldingi tarqatish hali tugamadi.", show_alert=True)
        try:
            targets = [t for t in await _targets(c.from_user) if t != c.from_user.id]
        except ApiError as e:
            return await c.answer(texts.error_text(e.code), show_alert=True)
        bc["running"] = True
        await c.answer("Boshlandi")
        await show(c, f"{E('rocket')} Yuborilmoqda: <b>{len(targets)}</b> ta foydalanuvchi. Tugagach xabar beraman.", None)
        bc["task"] = asyncio.create_task(_bc_run(bot, c.from_user.id, src, targets))  # keep a reference: unreferenced tasks can be garbage-collected

    async def _bc_run(bot: Bot, admin_id: int, src: int, targets: list[int]):
        ok = blocked = failed = 0
        kb = _shop_kb()
        try:
            for tid in targets:
                for _ in range(3):
                    try:
                        await bot.copy_message(tid, admin_id, src, reply_markup=kb)
                        ok += 1
                        break
                    except TelegramRetryAfter as e:
                        await asyncio.sleep(e.retry_after + 1)
                    except TelegramForbiddenError:
                        blocked += 1
                        break
                    except TelegramBadRequest:
                        failed += 1
                        break
                    except Exception:
                        log.exception("broadcast to %s failed", tid)
                        failed += 1
                        break
                else:
                    failed += 1
                await asyncio.sleep(0.05)  # stays under Telegram's ~30 messages/second limit
        finally:
            bc["running"] = False
            await bot.send_message(admin_id, f"{E('ok')} <b>Tarqatish tugadi</b>\n\nYetkazildi: <b>{ok}</b>\n"
                                             f"Botni bloklagan: <b>{blocked}</b>\nXato: <b>{failed}</b>")

    @router.callback_query(F.data == "adm:add", is_admin)
    async def add_start(c: CallbackQuery, state: FSMContext):
        await c.answer()
        await state.clear()
        await state.set_state(AddMoney.user)
        await c.message.answer(f"{E('money')} <b>Pul qo'shish</b>\n\nFoydalanuvchining <b>Telegram ID</b> raqamini yuboring.\n"
                               "└ U botning bosh ekranida «User ID» qatorida ko'rinadi.", reply_markup=_cancel_kb())

    @router.callback_query(F.data == "adm:cancel", is_admin)
    async def add_cancel(c: CallbackQuery, state: FSMContext):
        await state.clear()
        await c.answer("Bekor qilindi")
        await show(c, f"{E('no')} Bekor qilindi.", None)

    @router.message(StateFilter(AddMoney.user), is_admin)
    async def add_user(m: Message, state: FSMContext):
        tid = (m.text or "").strip().lstrip("@")
        if not tid.isdigit():
            return await m.answer("Faqat raqamlardan iborat Telegram ID yuboring (masalan 123456789).", reply_markup=_cancel_kb())
        try:
            res = await api.call(m.from_user, "GET", "/api/admin/users/", params={"q": tid, "limit": 50})
        except ApiError as e:
            return await m.answer(texts.error_text(e.code))
        u = next((x for x in res.get("results", []) if str(x.get("telegram_id")) == tid), None)
        if u is None:
            return await m.answer("Bu ID bilan foydalanuvchi topilmadi. U botga /start bosganmi? Boshqa ID yuboring.",
                                  reply_markup=_cancel_kb())
        await state.update_data(pk=u["id"], tid=tid, name=u.get("first_name") or "", uname=u.get("tg_username") or "",
                                balance=u.get("balance", 0))
        await state.set_state(AddMoney.amount)
        who = f"@{escape(u['tg_username'])}" if u.get("tg_username") else escape(u.get("first_name") or "—")
        await m.answer(f"{E('profile')} {who} · ID <code>{tid}</code>\n{E('wallet')} Balans: <b>{texts.uzs(u.get('balance', 0))}</b>\n\n"
                       "Qancha <b>qo'shamiz</b>? Summani yuboring (masalan <code>50000</code>).\n"
                       "└ Yechish uchun minus bilan: <code>-5000</code>", reply_markup=_cancel_kb())

    @router.message(StateFilter(AddMoney.amount), is_admin)
    async def add_amount(m: Message, state: FSMContext):
        amount = _parse_amount(m.text)
        if amount is None:
            return await m.answer(f"Summa noto'g'ri. Butun son yuboring, 1 dan {texts.uzs(MAX_ADJUST)} gacha.",
                                  reply_markup=_cancel_kb())
        key = uuid.uuid4().hex  # fixed for this confirmation: pressing the button twice credits once
        await state.update_data(amount=amount, key=key)
        d = await state.get_data()
        verb = "qo'shiladi" if amount > 0 else "yechiladi"
        await m.answer(f"{E('search')} <b>Tasdiqlang</b>\n\nFoydalanuvchi ID: <code>{d['tid']}</code>\n"
                       f"Summa: <b>{texts.uzs(abs(amount))}</b> {verb}\n"
                       f"Hozirgi balans: {texts.uzs(d['balance'])}\n"
                       f"Keyingi balans: <b>{texts.uzs(d['balance'] + amount)}</b>",
                       reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                           theme.btn("ok", "Tasdiqlash", "success", callback_data=f"adm:ok:{key}"),
                           theme.btn("cancel", "Bekor qilish", "danger", callback_data="adm:cancel")]]))

    @router.callback_query(F.data.startswith("adm:ok:"), is_admin)
    async def add_confirm(c: CallbackQuery, state: FSMContext):
        d = await state.get_data()
        if not d.get("key") or c.data != f"adm:ok:{d['key']}":
            return await c.answer("Bu tasdiqlash eskirgan. /admin dan qayta boshlang.", show_alert=True)
        reason = "Qo'lda to'ldirish (chek bo'yicha)" if d["amount"] > 0 else "Qo'lda yechish"
        try:
            res = await api.call(c.from_user, "POST", f"/api/admin/users/{d['pk']}/adjust/",
                                 json={"amount": d["amount"], "reason": reason, "idempotency_key": d["key"]})
        except ApiError as e:
            return await c.answer(texts.error_text(e.code), show_alert=True)
        await state.clear()
        await c.answer("Bajarildi")
        new_balance = res.get("user", {}).get("balance")
        await show(c, f"{E('ok')} <b>Bajarildi.</b> ID <code>{d['tid']}</code>: {texts.uzs(abs(d['amount']))} "
                      f"{'qo‘shildi' if d['amount'] > 0 else 'yechildi'}.\nYangi balans: <b>{texts.uzs(new_balance)}</b>\n"
                      "Foydalanuvchiga xabar yuborildi.", None)

    @router.message(Command("theme"), is_admin)
    async def theme_menu(m: Message, state: FSMContext):
        await state.clear()
        await theme.refresh(api, force=True)
        await m.answer(_theme_text(), reply_markup=_theme_kb(), parse_mode="HTML")

    @router.callback_query(F.data.startswith("th:"), is_admin)
    async def theme_action(c: CallbackQuery, state: FSMContext):
        parts = c.data.split(":")
        await c.answer()
        if parts[1] == "e" and parts[2] in SLOTS:
            await state.set_state(ThemeSet.emoji); await state.update_data(slot=parts[2])
            return await c.message.answer(f"«{SLOT_LABELS[parts[2]]}» uchun <b>bitta premium emoji</b> yuboring.\n"
                                          "Oddiyga qaytarish: «-» yuboring. Bekor: /theme", parse_mode="HTML")
        if parts[1] == "s" and parts[2] in STICKER_SLOTS:
            await state.set_state(ThemeSet.sticker); await state.update_data(slot=parts[2])
            return await c.message.answer(f"«{STICKER_SLOTS[parts[2]]}» uchun <b>stiker</b> yuboring.\n"
                                          "O'chirish: «-» yuboring. Bekor: /theme", parse_mode="HTML")
        if parts[1] == "bulk":
            await state.set_state(ThemeSet.bulk)
            order = " ".join(SLOTS.values())
            return await c.message.answer(
                "Bitta xabarda premium emoji'larni <b>shu tartibda</b> yuboring (nechta yuborsangiz, shuncha o'rin "
                f"to'ladi):\n\n{order}\n\n" + ", ".join(SLOT_LABELS.values()), parse_mode="HTML")
        if parts[1] == "clear":
            try:
                await api.update_theme(c.from_user, {"emoji": {s: "" for s in SLOTS}})
            except ApiError as e:
                return await c.message.answer(texts.error_text(e.code), parse_mode="HTML")
            await theme.refresh(api, force=True)
            await show(c, _theme_text(), _theme_kb())

    async def _save(m: Message, state: FSMContext, patch: dict, note: str):
        try:
            await api.update_theme(m.from_user, patch)
        except ApiError as e:
            return await m.answer(texts.error_text(e.code), parse_mode="HTML")
        await state.clear()
        await theme.refresh(api, force=True)
        await m.answer(f"{E('ok')} {note}\n\n" + _theme_text(), reply_markup=_theme_kb(), parse_mode="HTML")

    @router.message(StateFilter(ThemeSet.emoji), is_admin)
    async def got_emoji(m: Message, state: FSMContext):
        slot = (await state.get_data())["slot"]
        if (m.text or "").strip() == "-":
            return await _save(m, state, {"emoji": {slot: ""}}, "Oddiy emoji'ga qaytarildi.")
        ids = _custom_ids(m)
        if not ids:
            return await m.answer("Bu premium emoji emas. Premium emoji'lar panelidan (animatsiyali) bitta yuboring.")
        await _save(m, state, {"emoji": {slot: ids[0]}}, "Saqlandi.")

    @router.message(StateFilter(ThemeSet.bulk), is_admin)
    async def got_bulk(m: Message, state: FSMContext):
        ids = _custom_ids(m)
        if not ids:
            return await m.answer("Xabarda premium emoji topilmadi.")
        patch = dict(zip(SLOTS, ids))
        await _save(m, state, {"emoji": patch}, f"{len(patch)} ta belgi saqlandi.")

    @router.message(StateFilter(ThemeSet.sticker), is_admin)
    async def got_sticker(m: Message, state: FSMContext):
        slot = (await state.get_data())["slot"]
        if (m.text or "").strip() == "-":
            return await _save(m, state, {"stickers": {slot: ""}}, "Stiker o'chirildi.")
        if not m.sticker:
            return await m.answer("Iltimos, stiker yuboring.")
        await _save(m, state, {"stickers": {slot: m.sticker.file_id}}, "Stiker saqlandi.")

    return router
