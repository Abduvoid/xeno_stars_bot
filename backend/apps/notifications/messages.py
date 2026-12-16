"""Notification texts. Icons come from the admin's /theme (premium emoji), plain emoji otherwise."""
from html import escape

from apps.dashboard.theme import emoji as E


def uzs(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " so'm"


def _price_list() -> str:
    """Current storefront prices from the settings store (nothing hardcoded; unset items are skipped)."""
    from apps.dashboard import store
    lines = []
    star = store.get_int("stars_unit_price")
    if star:
        lines.append(f"{E('star')} 1 ta Stars — <b>{uzs(star)}</b>")
    for m in (3, 6, 12):
        p = store.get_int(f"premium_{m}m_price")
        if p:
            lines.append(f"{E('premium')} {m} oylik Premium — <b>{uzs(p)}</b>")
    return ("\n\n" + "\n".join(lines)) if lines else ""


def deposit_approved(amount):
    return f"{E('ok')} Hisobingizga <b>{uzs(amount)}</b> qo'shildi!" + _price_list()


def balance_adjusted(amount, reason=""):
    if amount > 0:
        return deposit_approved(amount)
    return f"{E('warn')} Hisobingizdan <b>{uzs(-amount)}</b> yechildi."


def deposit_rejected(amount, reason=""):
    return f"{E('no')} {uzs(amount)} lik depozit rad etildi." + (f"\nSabab: {escape(reason)}" if reason else "")
def deposit_expired(d):
    return (f"{E('ban')} {uzs(d.amount)} lik to'lov so'rovi (#{d.pk}) muddati tugadi va bekor qilindi. "
            "Agar pul o'tkazgan bo'lsangiz, admin bilan bog'laning.")
def admin_deposit_done(d, auto: bool, today_count: int, today_sum: int):
    u = d.user
    who = f"@{escape(u.tg_username)}" if u.tg_username else escape(u.first_name or "Foydalanuvchi")
    how = "avtomatik (bank SMS)" if auto else "admin tasdiqladi"
    return (f"{E('ok')} <b>{who} balans to'ldirdi</b>\n\n"
            f"{E('profile')} ID: <code>{u.telegram_id}</code>\n"
            f"{E('money')} Summa: <b>{uzs(d.amount)}</b>\n"
            f"{E('ok')} Holat: <b>Muvaffaqiyatli</b> · {how}\n\n"
            f"{E('wallet')} Bugun jami: <b>{today_count} ta · {uzs(today_sum)}</b>")


def admin_new_deposit(user, amount):
    return f"{E('card')} Yangi depozit: {uzs(amount)} — {escape(str(user))}. Ko'rib chiqish kerak."


def _what(o):
    if o.kind == "stars":
        return f"{o.quantity} Stars"
    if o.kind == "premium":
        return f"Premium {o.months} oy"
    return f"Gift: {escape(o.gift.name)}"


def order_completed(o): return f"{E('ok')} Buyurtma bajarildi: {_what(o)} → @{escape(o.recipient_username)}"
def order_manual(o):
    return f"{E('work')} Buyurtmangiz ({_what(o)} → @{escape(o.recipient_username)}) admin tomonidan qo'lda bajariladi."
def order_failed(o):
    text = (f"{E('no')} Buyurtma bajarilmadi: {_what(o)} → @{escape(o.recipient_username)}.\n"
            f"{E('money')} {uzs(o.total_price)} hisobingizga qaytarildi.")
    if o.failure_reason == "TON yetarli emas":
        text += f"\n\n{E('warn')} TON yetarli emas, admin bilan bog'laning."
    return text
def admin_order_completed(o):
    u = o.user
    who = f"@{escape(u.tg_username)}" if u.tg_username else escape(u.first_name or "Foydalanuvchi")
    return (f"{E('ok')} <b>{who} xarid qildi</b>\n\n"
            f"{E('receipt')} {_what(o)} → @{escape(o.recipient_username)}\n"
            f"{E('profile')} ID: <code>{u.telegram_id}</code>\n"
            f"{E('money')} Summa: <b>{uzs(o.total_price)}</b>\n"
            f"{E('ok')} Holat: <b>Muvaffaqiyatli</b> · avtomatik yetkazildi")


def _mask(name: str) -> str:
    return name[:3] + "***" if len(name) > 4 else name[:1] + "***"


def channel_order_done(o, manual=False):
    """Proof post for the orders channel. Usernames are masked: the channel is public."""
    u = o.user
    buyer = escape(u.first_name) if u.first_name else (f"@{escape(_mask(u.tg_username))}" if u.tg_username else "Mijoz")
    return (f"{E('ok')} <b>Yangi buyurtma bajarildi!</b>\n\n"
            f"{E('receipt')} {_what(o)}\n"
            f"{E('user')} Qabul qiluvchi: @{escape(_mask(o.recipient_username))}\n"
            f"{E('profile')} Xaridor: {buyer}\n"
            f"{E('money')} Summa: <b>{uzs(o.total_price)}</b>\n"
            f"{E('fire')} Holat: <b>Muvaffaqiyatli</b>\n\n"
            + _review(o)
            + (f"{E('star')} Siz ham buyurtma bering: @rmr_service_app" if manual
               else f"{E('star')} @rmr_service_app orqali bir necha soniyada!"))


def _review(o):
    return f"{E('help')} <b>Mijoz fikri:</b>\n<blockquote>{escape(o.review)}</blockquote>\n\n" if o.review else ""


def channel_order_proof(o):
    """A later post about an order that is already complete: the customer's review and/or a screenshot."""
    return (f"{E('ok')} <b>Yetkazilgan buyurtma</b>\n\n"
            f"{E('receipt')} {_what(o)} → @{escape(_mask(o.recipient_username))}\n\n"
            + _review(o) + f"{E('star')} Siz ham buyurtma bering: @rmr_service_app")


def admin_channel_failed(why):
    return f"{E('warn')} <b>Kanalga xabar chiqmadi</b>\nSabab: {escape(why)}"


def admin_order_manual(o, reason=""):
    u = o.user
    buyer = f"@{escape(u.tg_username)}" if u.tg_username else escape(u.first_name or "Foydalanuvchi")
    return (f"{E('work')} Qo'lda bajarish kerak: {_what(o)} → @{escape(o.recipient_username)} "
            f"({uzs(o.total_price)}), ID {o.public_id}\n{E('profile')} Xaridor: {buyer}"
            + (f"\n{E('warn')} Sabab: {escape(reason)}" if reason else ""))
def admin_order_alert(o, why): return f"{E('warn')} Buyurtma {o.public_id}: {escape(why)}"
def admin_sms_review(why, amount):
    return (f"{E('warn')} <b>Bank SMS avtomatik tasdiqlanmadi</b>\nSabab: {escape(why)}\n"
            f"Summa: {uzs(amount) if amount else '?'}\nTekshirib, depozitni qo'lda tasdiqlang.")


# ------------------------------------------------------------------ referrals
def _friend(u):
    return f"@{escape(u.tg_username)}" if u.tg_username else escape(u.first_name or "Foydalanuvchi")


def referral_joined(friend, progress, goal):
    return (f"{E('user')} <b>Yangi do'st {_friend(friend)} qo'shildi!</b>\n\n"
            "Referal hisoblanishi uchun do'stingiz botdan foydalanishi kerak, ya'ni gift, Stars yoki Premium "
            f"sotib olishi kerak.\n\n{E('chart')} Hisoblangan do'stlar: <b>{progress}/{goal}</b>")


def referral_qualified(friend, progress, goal):
    head = f"{E('ok')} <b>Do'stingiz {_friend(friend)} xarid qildi va referal hisoblandi!</b>\n\n"
    if progress == 0:
        return head + f"{E('gift')} <b>{goal} ta do'st shartni bajardi!</b> Sovg'angiz — Telegram gift — yuborilmoqda."
    return head + f"{E('chart')} Hisoblangan do'stlar: <b>{progress}/{goal}</b>. Yana <b>{goal - progress}</b> ta qoldi."


def referral_reward_sent(goal):
    return (f"{E('gift')} <b>Tabriklaymiz!</b>\n\n{goal} ta do'stingiz shartni bajardi. Sovg'a gift profilingizga "
            "yuborildi. Yana do'stlarni taklif qilib, keyingi sovg'ani oling!")


def admin_referral_reward(r, why):
    u = r.user
    who = f"@{escape(u.tg_username)}" if u.tg_username else escape(u.first_name or str(u.telegram_id))
    return (f"{E('warn')} <b>Referal sovg'asi yuborilmadi</b>\n\nKimga: {who} (ID <code>{u.telegram_id}</code>), "
            f"{r.number}-sovg'a\nSabab: {escape(why)}")
