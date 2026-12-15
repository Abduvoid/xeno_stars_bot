"""Inline-first navigation: one menu message that edits itself, coloured buttons, premium icons from the theme."""
from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup, WebAppInfo

from bot.services.theme import theme

T = theme
B_MENU = "Menyu"     # the only persistent reply button
B_APP = "Ilova"
# Labels of the old 8-button reply keyboard: people may still have it open, so they keep working.
LEGACY = {"⭐ Stars olish": "stars", "🎁 Gift olish": "gift", "💎 Premium olish": "premium", "👤 Profil": "profile",
          "🏆 Top foydalanuvchilar": "top", "📢 Buyurtmalar kanali": "channel", "ℹ️ Yordam": "help",
          "🌐 Web App ochish": "app"}


QUICK_AMOUNTS = (10_000, 25_000, 50_000, 100_000, 250_000, 500_000)  # suggestions, not prices


def webapp_info(webapp_url: str, path: str = ""):
    return WebAppInfo(url=f"{webapp_url}{path}") if webapp_url.startswith("https://") else None


def _m(rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[r for r in rows if r])


def reply_menu(webapp_url: str) -> ReplyKeyboardMarkup:
    row = [T.kbtn("home", B_MENU)]
    if wa := webapp_info(webapp_url):
        row.append(T.kbtn("app", B_APP, web_app=wa))
    return ReplyKeyboardMarkup(keyboard=[row], resize_keyboard=True, is_persistent=True,
                               input_field_placeholder="Menyu tugmasini bosing")


def home_kb(webapp_url: str, channel_url: str | None) -> InlineKeyboardMarkup:
    wa = webapp_info(webapp_url)
    return _m([
        [T.btn("star", "Stars olish", "success", callback_data="nav:stars"),
         T.btn("premium", "Premium olish", "success", callback_data="nav:premium")],
        [T.btn("gift", "Gift olish", callback_data="nav:gift"), T.btn("topup", "Balans to'ldirish", callback_data="topup")],
        [T.btn("profile", "Profil", callback_data="nav:profile"), T.btn("orders", "Buyurtmalarim", callback_data="orders")],
        [T.btn("top", "Reyting", callback_data="nav:top"),
         T.btn("channel", "Kanal", url=channel_url) if channel_url else T.btn("help", "Yordam", callback_data="nav:help")],
        [T.btn("help", "Yordam", callback_data="nav:help")] if channel_url else None,
        [T.btn("invite", "Do'st taklif qilish — sovg'a olish", "success", callback_data="nav:ref")],
        [T.btn("app", "Ilovani ochish", "primary", web_app=wa)] if wa else None,
    ])


def back_row(to: str = "home"):
    return [T.btn("back", "Orqaga", callback_data=to)]


def back_kb(to: str = "home") -> InlineKeyboardMarkup:
    return _m([back_row(to)])


def profile_kb() -> InlineKeyboardMarkup:
    return _m([
        [T.btn("topup", "Balansni to'ldirish", "success", callback_data="topup")],
        [T.btn("receipt", "Depozitlarim", callback_data="deposits"), T.btn("orders", "Buyurtmalarim", callback_data="orders")],
        back_row(),
    ])


def help_kb(admin_username: str) -> InlineKeyboardMarkup:
    return _m([[T.btn("user", "Admin bilan bog'lanish", "primary", url=f"https://t.me/{admin_username}")], back_row()])


def section_kb(webapp_url: str, path: str) -> InlineKeyboardMarkup:
    wa = webapp_info(webapp_url, path)
    return _m([[T.btn("app", "Ilovada ochish", "primary", web_app=wa)] if wa else None, back_row()])


def cancel_kb() -> InlineKeyboardMarkup:
    return _m([[T.btn("cancel", "Bekor qilish", "danger", callback_data="cancel")]])


def cards_kb(cards: list[dict]) -> InlineKeyboardMarkup:
    rows = [[T.btn("card", f"{c['bank_name']} · ****{c['card_number'][-4:]}", "primary", callback_data=f"card:{c['id']}")]
            for c in cards]
    rows.append([T.btn("cancel", "Bekor qilish", "danger", callback_data="cancel")])
    return _m(rows)


def amounts_kb(min_dep: int, max_dep: int) -> InlineKeyboardMarkup:
    """Shortcut buttons only (typing any amount works); filtered by the admin's limits from the backend."""
    from bot.services.texts import uzs
    opts = [v for v in QUICK_AMOUNTS if min_dep <= v <= max_dep][:6]
    rows, row = [], []
    for v in opts:
        row.append(T.btn(None, uzs(v), callback_data=f"amt:{v}"))
        if len(row) == 2:
            rows.append(row); row = []
    rows.append(row or None)
    rows.append([T.btn("cancel", "Bekor qilish", "danger", callback_data="cancel")])
    return _m(rows)


def pay_kb(deposit_id: str) -> InlineKeyboardMarkup:
    """Payment request screen: the card number is a tap-to-copy <code> in the text."""
    return _m([
        [T.btn("ok", "To'lovni tekshirish", "success", callback_data=f"paychk:{deposit_id}")],
        [T.btn("cancel", "Bekor qilish", "danger", callback_data=f"cancel_dep:{deposit_id}")],
    ])


def admin_review_kb(deposit_id: str) -> InlineKeyboardMarkup:
    return _m([[T.btn("ok", "Tasdiqlash", "success", callback_data=f"dep:ok:{deposit_id}"),
                T.btn("cancel", "Rad etish", "danger", callback_data=f"dep:no:{deposit_id}")]])


def referral_kb(link: str, share_text: str) -> InlineKeyboardMarkup:
    from urllib.parse import quote
    share = f"https://t.me/share/url?url={quote(link, safe='')}&text={quote(share_text, safe='')}"
    return _m([[T.btn("invite", "Do'stlarga yuborish", "primary", url=share)], back_row()])
