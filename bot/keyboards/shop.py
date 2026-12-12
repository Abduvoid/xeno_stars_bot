from urllib.parse import quote

from aiogram.types import InlineKeyboardMarkup as M

from bot.services.texts import uzs
from bot.services.theme import theme as T


def _back(to="home", text="Orqaga"):
    return [T.btn("back", text, callback_data=to)]


def _grid(buttons, cols=2):
    rows = [buttons[i:i + cols] for i in range(0, len(buttons), cols)]
    return rows  # a last, shorter row stretches to full width in Telegram


def recipient_kb() -> M:
    return M(inline_keyboard=[[T.btn("profile", "O'zim uchun", "primary", callback_data="rcpt:self")], _back()])


def packages_kb(pk: list[dict]) -> M:
    btns = [T.btn("star", f"{p['quantity']} — {uzs(p['price'])}", "success", callback_data=f"qty:{p['quantity']}")
            for p in pk]
    return M(inline_keyboard=[*_grid(btns), _back("nav:stars")])


def gifts_kb(gifts: list[dict]) -> M:
    btns = [T.btn("gift", f"{g['name']} — {uzs(g['price'])}", "success", callback_data=f"gift:{g['id']}")
            for g in gifts if g["is_available"]]
    return M(inline_keyboard=[*_grid(btns, 1 if any(len(g["name"]) > 12 for g in gifts) else 2), _back("nav:gift")])


def months_kb(plans: list[dict]) -> M:
    label = {1: "1 oy", 3: "3 oy", 6: "6 oy", 12: "1 yil"}
    btns = [T.btn("premium", f"{label[p['months']]} — {uzs(p['price']) if p['price'] else 'tez orada'}",
                  "success" if p["price"] else None, callback_data=f"months:{p['months']}") for p in plans]
    return M(inline_keyboard=[*_grid(btns), _back("nav:premium")])


def confirm_recipient_kb() -> M:
    return M(inline_keyboard=[[T.btn("ok", "Ha, to'g'ri", "success", callback_data="rcpt:yes"),
                               T.btn("cancel", "Boshqa username", "danger", callback_data="flow:restart")]])


def back_to_flow_kb() -> M:
    return M(inline_keyboard=[_back("flow:back")])


def confirm_kb(enough: bool, pay_now: bool = False) -> M:
    if enough:
        first = T.btn("ok", "Tasdiqlash", "success", callback_data="order:yes")
    elif pay_now:
        first = T.btn("card", "To'lov qilish", "success", callback_data="paynow")
    else:
        first = T.btn("topup", "Balans to'ldirish", "success", callback_data="topup")
    return M(inline_keyboard=[[first, T.btn("cancel", "Bekor qilish", "danger", callback_data="cancel")]])


def contact_admin_kb(admin_username: str, message: str) -> M:
    url = f"https://t.me/{admin_username.lstrip('@')}?text={quote(message)}"
    return M(inline_keyboard=[[T.btn("user", "Admin bilan bog'lanish", "success", url=url)],
                              [T.btn("orders", "Buyurtmalarim", callback_data="orders"),
                               T.btn("home", "Bosh menyu", "primary", callback_data="home")]])


def after_order_kb() -> M:
    return M(inline_keyboard=[[T.btn("orders", "Buyurtmalarim", callback_data="orders"),
                               T.btn("star", "Yana xarid", "success", callback_data="nav:stars")],
                              [T.btn("home", "Bosh menyu", "primary", callback_data="home")]])
