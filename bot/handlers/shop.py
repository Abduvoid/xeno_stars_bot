"""Stars / Gift / Premium purchase flows. Every step edits the same message when the user taps a button."""
import asyncio
import logging
import uuid
from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.keyboards import main as kb
from bot.keyboards import shop as skb
from bot.services import texts
from bot.services.api import ApiError
from bot.services.theme import E
from bot.services.ui import show
from bot.states.shop import Shop
from bot.states.topup import TopUp

log = logging.getLogger(__name__)
router = Router(name="shop")

FLOW = {"stars": ("star", "Stars xarid qilish", "Stars yuborilishi kerak bo'lgan"),
        "gift": ("gift", "Gift yuborish", "Gift yuborilishi kerak bo'lgan"),
        "premium": ("premium", "Telegram Premium", "Premium ulanishi kerak bo'lgan")}


def _direct_pay(d: dict) -> bool:
    """1-month Premium is paid straight from the order screen (the admin connects it by hand)."""
    return d.get("flow") == "premium" and d.get("months") == 1


async def place_order_now(api, c: CallbackQuery, state: FSMContext):
    d = await state.get_data()
    if d.get("placing"):
        return await c.answer("Kuting…")
    await state.update_data(placing=True)
    body = {"recipient_username": d["username"], "idempotency_key": d["idem"],
            "confirm_unverified": d.get("unverified", False)}
    try:
        if d["flow"] == "stars":
            o = await api.call(c.from_user, "POST", "/api/stars/orders/", json={**body, "quantity": d["qty"]})
        elif d["flow"] == "premium":
            o = await api.call(c.from_user, "POST", "/api/premium/orders/", json={**body, "months": d["months"]})
        else:
            o = await api.call(c.from_user, "POST", "/api/gifts/orders/", json={**body, "gift_id": d["gift_id"]})
    except ApiError as e:
        await state.update_data(placing=False)
        await state.set_state(Shop.confirm)
        await c.answer()
        return await show(c, texts.error_text(e.code),
                          skb.confirm_kb(e.code != "insufficient_funds", _direct_pay(d)))
    await state.clear()
    await c.answer("Buyurtma qabul qilindi!")
    if _direct_pay(d):
        try:
            admin = (await api.public_settings())["admin_username"]
        except ApiError:
            admin = ""  # the order exists either way: fall through to the ordinary order card
        if admin:
            return await show(c, texts.premium_contact_card(o, admin),
                              skb.contact_admin_kb(admin, texts.premium_admin_message(o)))
    sent = await show(c, texts.order_card(o), skb.after_order_kb())
    if o["status"] == "processing" and sent is not None:
        task = asyncio.create_task(follow_order(api, c.from_user, sent, o))
        _following.add(task)
        task.add_done_callback(_following.discard)


def setup(cfg, api):
    async def start(event, state: FSMContext, flow: str):
        await state.clear()
        await state.update_data(flow=flow)
        await state.set_state(Shop.username)
        slot, title, who = FLOW[flow]
        await show(event, f"{E(slot)} <b>{title}</b>\n\n"
                          f"{E('search')} {who} foydalanuvchi username'ini kiriting:\n"
                          f"└ Misol: <code>@username</code>", skb.recipient_kb())

    @router.callback_query(F.data.in_({"nav:stars", "nav:gift", "nav:premium"}))
    async def nav_flow(c: CallbackQuery, state: FSMContext):
        await c.answer()
        await start(c, state, c.data[4:])

    @router.message(F.text.in_({k for k, v in kb.LEGACY.items() if v in FLOW}))
    async def legacy_flow(m: Message, state: FSMContext):
        await start(m, state, kb.LEGACY[m.text])

    # ------------------------------------------------------------------ recipient
    async def use_recipient(event, state: FSMContext, raw: str):
        try:
            r = await api.call(event.from_user, "POST", "/api/recipients/resolve/", json={"username": raw})
        except ApiError as e:
            return await show(event, texts.error_text(e.code), skb.recipient_kb())
        if r["state"] == "invalid":
            return await show(event, f"{E('warn')} {escape(r['message'])}\n\nQaytadan kiriting:", skb.recipient_kb())
        await state.update_data(username=r["username"], unverified=r["state"] != "verified")
        # No "is this username right?" prompt: the confirm screen shows the recipient anyway.
        await next_step(event, state)

    @router.message(Shop.username)
    async def typed_username(m: Message, state: FSMContext):
        await use_recipient(m, state, m.text or "")

    @router.callback_query(Shop.username, F.data == "rcpt:self")
    async def for_myself(c: CallbackQuery, state: FSMContext):
        if not c.from_user.username:
            return await c.answer("Sizda Telegram username yo'q. Sozlamalardan username o'rnating.", show_alert=True)
        await c.answer()
        await use_recipient(c, state, c.from_user.username)

    @router.callback_query(Shop.username, F.data == "rcpt:yes")
    async def recipient_confirmed(c: CallbackQuery, state: FSMContext):
        await c.answer()
        await next_step(c, state)

    # ------------------------------------------------------------------ product choice
    async def next_step(event, state: FSMContext):
        d = await state.get_data()
        flow, to = d["flow"], escape(d["username"])
        try:
            if flow == "stars":
                p = await api.call(event.from_user, "GET", "/api/stars/packages/")
                if not p["unit_price"]:
                    await state.clear()
                    return await show(event, texts.error_text("price_not_configured"), kb.back_kb())
                await state.update_data(unit=p["unit_price"], min_qty=p["min_qty"], max_qty=p["max_qty"])
                await state.set_state(Shop.quantity)
                return await show(event,
                    f"{E('star')} <b>Telegram Stars buyurtma</b>\n\n"
                    f"{E('user')} Qabul qiluvchi: <b>@{to}</b>\n"
                    f"<blockquote>{E('min')} Minimal: <b>{p['min_qty']}</b>\n{E('max')} Maksimal: <b>{p['max_qty']}</b>\n"
                    f"{E('rate')} 1 Stars = <b>{texts.uzs(p['unit_price'])}</b></blockquote>\n"
                    "Kerakli miqdorni tanlang yoki raqam bilan yuboring:", skb.packages_kb(p["packages"]))
            if flow == "gift":
                g = await api.call(event.from_user, "GET", "/api/gifts/")
                if not any(x["is_available"] for x in g["gifts"]):
                    await state.clear()
                    return await show(event, f"{E('gift')} Hozircha mavjud giftlar yo'q.", kb.back_kb())
                await state.set_state(Shop.gift)
                return await show(event, f"{E('gift')} <b>Gift tanlang</b>\n\n{E('user')} Qabul qiluvchi: <b>@{to}</b>\n"
                                         f"<blockquote>{E('warn')} Gift darhol borishi uchun qabul qiluvchi botga /start bosgan bo'lsin."
                                         " Aks holda admin qo'lda yuboradi.</blockquote>",
                                  skb.gifts_kb(g["gifts"]))
            p = await api.call(event.from_user, "GET", "/api/premium/")
            await state.set_state(Shop.months)
            await show(event, f"{E('premium')} <b>Telegram Premium</b>\n\n{E('user')} Qabul qiluvchi: <b>@{to}</b>\n\n"
                              "Muddatni tanlang:", skb.months_kb(p["plans"]))
        except ApiError as e:
            await state.clear()
            await show(event, texts.error_text(e.code), kb.back_kb())

    # ------------------------------------------------------------------ confirmation
    async def show_confirm(event, state: FSMContext, rows: list[tuple[str, str]], total: int):
        try:
            w = await api.call(event.from_user, "GET", "/api/wallet/")
        except ApiError as e:
            return await show(event, texts.error_text(e.code), kb.back_kb())
        d = await state.get_data()
        enough = w["balance"] >= total
        # One idempotency key per confirmation screen: tapping "confirm" twice can never create two orders.
        await state.update_data(idem=uuid.uuid4().hex, total=total)
        await state.set_state(Shop.confirm)
        body = "\n".join(f"{icon} {label}: <b>{value}</b>" for icon, label, value in
                         [(E("user"), "Qabul qiluvchi", f"@{escape(d['username'])}"), *rows,
                          (E("money"), "Narxi", texts.uzs(total)), (E("wallet"), "Balansingiz", texts.uzs(w["balance"]))])
        tail = (f"{E('ok')} To'lovdan keyin qoladi: <b>{texts.uzs(w['balance'] - total)}</b>" if enough else
                f"{E('warn')} <b>Balans yetarli emas.</b> Yana <b>{texts.uzs(total - w['balance'])}</b> qo'shishingiz kerak.")
        await show(event, f"{E('receipt')} <b>Buyurtmani tasdiqlang</b>\n\n{body}\n\n{tail}",
                   skb.confirm_kb(enough, _direct_pay(d)))

    async def stars_confirm(event, state, qty):
        d = await state.get_data()
        if not d["min_qty"] <= qty <= d["max_qty"]:
            return await show(event, f"{E('warn')} Miqdor <b>{d['min_qty']}</b> dan <b>{d['max_qty']}</b> gacha "
                                     "bo'lishi kerak. Qaytadan yuboring:", skb.back_to_flow_kb())
        await state.update_data(qty=qty)
        await show_confirm(event, state, [(E("star"), "Stars", f"{qty}")], qty * d["unit"])

    @router.callback_query(Shop.quantity, F.data.startswith("qty:"))
    async def pick_qty(c: CallbackQuery, state: FSMContext):
        await c.answer()
        await stars_confirm(c, state, int(c.data.split(":", 1)[1]))

    @router.message(Shop.quantity)
    async def custom_qty(m: Message, state: FSMContext):
        q = texts.parse_amount(m.text or "")
        if q is None:
            return await m.answer(f"{E('warn')} Miqdorni raqamlarda yuboring. Masalan: <code>150</code>",
                                  reply_markup=skb.back_to_flow_kb())
        await stars_confirm(m, state, q)

    @router.callback_query(Shop.gift, F.data.startswith("gift:"))
    async def pick_gift(c: CallbackQuery, state: FSMContext):
        await c.answer()
        gid = int(c.data.split(":", 1)[1])
        try:
            g = next(x for x in (await api.call(c.from_user, "GET", "/api/gifts/"))["gifts"]
                     if x["id"] == gid and x["is_available"])
        except (ApiError, StopIteration):
            return await show(c, texts.error_text("gift_unavailable"), kb.back_kb())
        await state.update_data(gift_id=gid)
        await show_confirm(c, state, [(E("gift"), "Gift", escape(g["name"]))], g["price"])

    @router.callback_query(Shop.months, F.data.startswith("months:"))
    async def pick_months(c: CallbackQuery, state: FSMContext):
        months = int(c.data.split(":", 1)[1])
        try:
            price = next(p["price"] for p in (await api.call(c.from_user, "GET", "/api/premium/"))["plans"]
                         if p["months"] == months)
        except (ApiError, StopIteration):
            await c.answer()
            return await show(c, texts.error_text("network"), kb.back_kb())
        if not price:
            return await c.answer("Bu muddat narxi hali belgilanmagan.", show_alert=True)
        await c.answer()
        await state.update_data(months=months)
        label = "1 yil" if months == 12 else f"{months} oy"
        await show_confirm(c, state, [(E("premium"), "Premium", label)], price)

    @router.callback_query(F.data == "flow:restart")
    async def restart_flow(c: CallbackQuery, state: FSMContext):
        await c.answer()
        await start(c, state, (await state.get_data()).get("flow") or "stars")

    @router.callback_query(F.data == "flow:back")
    async def back_to_flow(c: CallbackQuery, state: FSMContext):
        await c.answer()
        d = await state.get_data()
        if d.get("flow") and d.get("username"):
            return await next_step(c, state)
        await start(c, state, d.get("flow") or "stars")

    @router.callback_query(Shop.confirm, F.data == "order:yes")
    async def place_order(c: CallbackQuery, state: FSMContext):
        await place_order_now(api, c, state)

    @router.callback_query(Shop.confirm, F.data == "paynow")
    async def pay_now(c: CallbackQuery, state: FSMContext):
        """Open a payment request for what is missing; «To'lovni tekshirish» then places the order."""
        await c.answer()
        d = await state.get_data()
        try:
            s = await api.public_settings()
            w = await api.call(c.from_user, "GET", "/api/wallet/")
            amount = max(d["total"] - w["balance"], s["min_deposit"])
            cards = [x for x in await api.call(c.from_user, "GET", "/api/cards/")
                     if (not x["min_payment"] or amount >= x["min_payment"])
                     and (not x["max_payment"] or amount <= x["max_payment"])]
            if not cards:
                return await show(c, f"{E('warn')} Hozircha faol karta yo'q. Admin bilan bog'laning.", kb.back_kb())
            dep = await api.call(c.from_user, "POST", "/api/wallet/topup/",
                                 json={"card_id": cards[0]["id"], "amount": amount})
        except ApiError as e:
            return await show(c, texts.error_text(e.code), kb.back_kb())
        await state.update_data(then_order=dep["id"], deposit_id=dep["id"], card=cards[0], amount=dep["amount"])
        await state.set_state(TopUp.receipt)
        await show(c, texts.payment_text(dep, then_order=True), kb.pay_kb(dep["id"]))

    return router


_following: set = set()  # keeps the background tasks referenced until they finish


async def follow_order(api, user, message, o, every=3, tries=60):
    """Edit the order message as soon as the backend reports a new status (completed only on supplier confirmation)."""
    for _ in range(tries):
        await asyncio.sleep(every)
        try:
            fresh = await api.call(user, "GET", f"/api/orders/{o['id']}/")
        except Exception:
            continue
        if fresh["status"] != o["status"]:
            try:
                await message.edit_text(texts.order_card(fresh), reply_markup=skb.after_order_kb(), parse_mode="HTML")
            except Exception:
                log.info("could not update order message %s", o["id"])
            if fresh["status"] != "processing":
                return
            o = fresh
