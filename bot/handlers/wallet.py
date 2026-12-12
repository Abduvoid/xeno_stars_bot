import io
import logging
from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.handlers.shop import place_order_now
from bot.keyboards import main as kb
from bot.services import texts
from bot.services.api import ApiError
from bot.states.topup import TopUp
from bot.services.theme import E
from bot.services.ui import show

log = logging.getLogger(__name__)
router = Router(name="wallet")


def setup(cfg, api):
    @router.callback_query(F.data == "topup")
    async def start_topup(c: CallbackQuery, state: FSMContext):
        await c.answer()
        try:
            s = await api.public_settings()
        except ApiError as e:
            return await show(c, texts.error_text(e.code), kb.back_kb())
        await state.clear()
        await state.set_state(TopUp.amount)
        await show(c, f"{E('topup')} <b>Balansni to'ldirish</b>\n\n"
                      f"{E('money')} Summani tanlang yoki yozib yuboring (so'm).\n"
                      f"└ Misol: <code>15000</code>",
                   kb.amounts_kb(s["min_deposit"], s["max_deposit"]))

    async def choose_card(event, state: FSMContext, amount: int):
        user = event.from_user
        try:
            s = await api.public_settings()
            if not s["min_deposit"] <= amount <= s["max_deposit"]:
                return await show(event, f"{E('warn')} Summa {texts.uzs(s['min_deposit'])} dan "
                                         f"{texts.uzs(s['max_deposit'])} gacha bo'lishi kerak.", kb.cancel_kb())
            cards = await api.call(user, "GET", "/api/cards/")
        except ApiError as e:
            return await show(event, texts.error_text(e.code), kb.cancel_kb())
        cards = [c for c in cards if (not c["min_payment"] or amount >= c["min_payment"])
                 and (not c["max_payment"] or amount <= c["max_payment"])]
        if not cards:
            await state.clear()
            return await show(event, f"{E('warn')} Hozircha bu summa uchun faol karta yo'q. Admin bilan bog'laning.",
                              kb.back_kb())
        if len(cards) == 1:  # nothing to choose: go straight to the payment request
            return await create_deposit(event, state, cards[0], amount)
        await state.update_data(amount=amount, cards={str(c["id"]): c for c in cards})
        await state.set_state(TopUp.card)
        await show(event, f"{E('money')} Summa: <b>{texts.uzs(amount)}</b>\n\n{E('card')} To'lov kartasini tanlang:",
                   kb.cards_kb(cards))

    async def create_deposit(event, state: FSMContext, card: dict, amount: int):
        try:
            dep = await api.call(event.from_user, "POST", "/api/wallet/topup/",
                                 json={"card_id": card["id"], "amount": amount})
        except ApiError as e:
            return await show(event, texts.error_text(e.code), kb.cancel_kb())
        # The backend may add a unique tail (auto mode): the user must pay dep["amount"], not what they typed.
        await state.update_data(deposit_id=dep["id"], card=card, cards=None, amount=dep["amount"],
                                auto=bool(dep.get("auto_confirm")))
        await state.set_state(TopUp.receipt)
        await show(event, texts.payment_text(dep), kb.pay_kb(dep["id"]))

    @router.callback_query(TopUp.amount, F.data.startswith("amt:"))
    async def quick_amount(c: CallbackQuery, state: FSMContext):
        await c.answer()
        await choose_card(c, state, int(c.data.split(":", 1)[1]))

    @router.message(TopUp.amount)
    async def got_amount(m: Message, state: FSMContext):
        amount = texts.parse_amount(m.text or "")
        if amount is None:
            return await m.answer(f"{E('warn')} Summani raqamlarda kiriting. Masalan: <code>50000</code>",
                                  reply_markup=kb.cancel_kb())
        await choose_card(m, state, amount)

    @router.callback_query(TopUp.card, F.data.startswith("card:"))
    async def chose_card(c: CallbackQuery, state: FSMContext):
        data = await state.get_data()
        card = data.get("cards", {}).get(c.data.split(":", 1)[1])
        if not card:
            return await c.answer("Karta topilmadi", show_alert=True)
        await c.answer()
        await create_deposit(c, state, card, data["amount"])

    @router.callback_query(F.data.startswith("paychk:"))
    async def check_payment(c: CallbackQuery, state: FSMContext, bot: Bot):
        dep_id = c.data.split(":", 1)[1]
        try:
            d = await api.call(c.from_user, "GET", f"/api/wallet/deposits/{dep_id}/")
            if d["status"] == "pending" and not d.get("auto_confirm"):
                # Manual mode: the user says they paid -> the admin gets approve/reject buttons.
                d = await api.call(c.from_user, "POST", f"/api/wallet/deposits/{dep_id}/paid/",
                                   headers={"X-Bot-Secret": api.bot_secret})
                await _notify_admin(bot, cfg, c.from_user, d)
                return await c.answer("So'rovingiz adminga yuborildi. Tasdiqlangach balans to'ladi va xabar keladi.",
                                      show_alert=True)
        except ApiError as e:
            return await c.answer(texts.error_text(e.code), show_alert=True)
        st = d["status"]
        if st == "pending":
            return await c.answer("To'lov hali tushmadi. Pul o'tkazgan bo'lsangiz, 1–2 daqiqadan so'ng qayta tekshiring.",
                                  show_alert=True)
        if st == "under_review":
            return await c.answer("To'lov tekshirilmoqda. Tasdiqlangach xabar keladi.", show_alert=True)
        if st == "approved":
            data = await state.get_data()
            if str(data.get("then_order")) == dep_id:  # paid from a Premium order screen: place the order now
                return await place_order_now(api, c, state)
        await c.answer()
        await state.clear()
        if st == "approved":
            return await show(c, f"{E('ok')} <b>To'lov tasdiqlandi!</b>\n\n"
                                 f"{E('money')} Balansga <b>{texts.uzs(d['amount'])}</b> qo'shildi.", kb.back_kb())
        if st == "expired":
            return await show(c, f"{E('ban')} <b>To'lov so'rovi muddati tugadi.</b>\n\n"
                                 "Pul o'tkazgan bo'lsangiz, admin bilan bog'laning. Aks holda yangi so'rov yarating.",
                              kb.back_kb())
        await show(c, f"{texts.STATUS_UZ[st]}" + (f"\nSabab: {escape(d['reject_reason'])}" if d.get("reject_reason") else ""),
                   kb.back_kb())

    @router.callback_query(F.data.startswith("cancel_dep:"))
    async def cancel_deposit(c: CallbackQuery, state: FSMContext):
        try:
            await api.call(c.from_user, "POST", f"/api/wallet/deposits/{c.data.split(':', 1)[1]}/cancel/")
        except ApiError as e:
            return await c.answer(texts.error_text(e.code), show_alert=True)
        await state.clear()
        await c.answer("To'lov bekor qilindi")
        await show(c, f"{E('cancel')} To'lov bekor qilindi.", kb.back_kb())

    @router.message(TopUp.receipt, F.photo | F.document)
    async def got_receipt(m: Message, state: FSMContext, bot: Bot):
        data = await state.get_data()
        if m.photo:
            tg_file, name, kind = m.photo[-1], "receipt.jpg", "photo"
        else:
            tg_file, name, kind = m.document, m.document.file_name or "receipt.pdf", "document"
        if (tg_file.file_size or 0) > 5 * 1024 * 1024:
            return await m.answer(texts.error_text("bad_receipt"), reply_markup=kb.cancel_kb())
        buf = io.BytesIO()
        await bot.download(tg_file, destination=buf)
        try:
            await api.call(m.from_user, "POST", f"/api/wallet/deposits/{data['deposit_id']}/receipt/",
                           files={"receipt": (name, buf.getvalue())},
                           headers={"X-Bot-Secret": api.bot_secret})  # bot sends its own admin alert
        except ApiError as e:
            return await m.answer(texts.error_text(e.code), reply_markup=kb.cancel_kb())
        await state.clear()
        await m.answer(f"{E('ok')} <b>Chek qabul qilindi!</b>\n\n{E('clock')} To'lov tekshirilmoqda. "
                       "Tasdiqlangach, balansingiz to'ldiriladi va sizga xabar keladi.", reply_markup=kb.back_kb())
        await _notify_admin(bot, cfg, m.from_user,
                            {"id": data["deposit_id"], "amount": data["amount"], "bank_name": data["card"]["bank_name"],
                             "card_last4": data["card"]["card_number"][-4:]},
                            tg_file.file_id, kind)

    @router.message(TopUp.receipt)
    async def need_receipt(m: Message, state: FSMContext):
        await m.answer(f"{E('clock')} To'lovni qilgach, yuqoridagi <b>«To'lovni tekshirish»</b> tugmasini bosing. "
                       "Chek rasmini (yoki PDF) yuborsangiz ham bo'ladi.", reply_markup=kb.back_kb())

    return router


async def _notify_admin(bot: Bot, cfg, u, d: dict, file_id: str | None = None, kind: str | None = None):
    """Admin alert with approve/reject buttons; with the receipt attached when there is one."""
    if not cfg.admin_id:
        log.warning("ADMIN_TELEGRAM_ID not set; admin was not notified")
        return
    who = "@" + escape(u.username) if u.username else escape(u.full_name)
    text = (f"{E('card')} <b>Yangi depozit</b>" + ("" if file_id else " · <i>chek yo'q, «to'ladim» bosildi</i>") + "\n"
            f"{E('profile')} {who} (<code>{u.id}</code>)\n"
            f"{E('money')} <b>{texts.uzs(d['amount'])}</b>\n"
            f"{E('bank')} {escape(d.get('bank_name') or '')} (****{d.get('card_last4', '')})\n\n"
            f"{E('search')} Bank ilovasida pul tushganini tekshirib, tasdiqlang.")
    markup = kb.admin_review_kb(d["id"])
    try:
        if file_id is None:
            await bot.send_message(cfg.admin_id, text, reply_markup=markup)
        else:
            send = bot.send_photo if kind == "photo" else bot.send_document
            await send(cfg.admin_id, file_id, caption=text, reply_markup=markup)
    except Exception:  # Telegram errors must not break the user's flow
        log.exception("failed to notify admin about deposit %s", d["id"])
