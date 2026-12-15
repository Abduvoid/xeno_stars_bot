"""All user-facing text. Prices are always passed in from backend settings, never hardcoded."""
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

from bot.services.theme import E


BRAND = "RMR STARS BOT"


def uzs(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " so'm"


def parse_amount(text: str) -> int | None:
    digits = "".join(ch for ch in (text or "") if ch.isdigit() or ch.isspace()).replace(" ", "")
    if not digits or not digits.isdigit() or len(digits) > 12:
        return None
    return int(digits)


def stars_price(s: dict) -> str:
    return uzs(s["stars_unit_price"]) if s.get("stars_unit_price") else "Admin belgilagan narx"


def premium_price(s: dict, key: str) -> str:
    v = s.get(key)
    return uzs(v) if v else "Admin belgilagan narx"


def help_text(s: dict) -> str:
    return (
        f"{E('help')} <b>Yordam</b>\n\n"
        "Bu bot orqali Telegram Stars xarid qilish, Premium olish va Gift yuborish mumkin.\n\n"
        f"{E('star')} <b>Stars narxi:</b> 1 Stars = {stars_price(s)}\n\n"
        f"{E('premium')} <b>Premium narxlari</b>\n"
        f"├ 1 oy — {premium_price(s, 'premium_1m_price')}\n"
        f"├ 3 oy — {premium_price(s, 'premium_3m_price')}\n"
        f"├ 6 oy — {premium_price(s, 'premium_6m_price')}\n"
        f"└ 1 yil — {premium_price(s, 'premium_12m_price')}\n\n"
        f"{E('star')} <b>Stars olish</b>\n1. «Stars» tugmasini bosing.\n2. Username kiriting.\n"
        "3. Paketni tanlang va tasdiqlang.\n\n"
        f"{E('premium')} <b>Premium olish</b>\n1. «Telegram Premium» tugmasini bosing.\n2. Username kiriting.\n"
        "3. Muddatni tanlang va tasdiqlang.\n\n"
        f"{E('gift')} <b>Gift yuborish</b>\n1. «Gift» tugmasini bosing.\n2. Username kiriting.\n"
        "3. Gift tanlang va tasdiqlang.\n\n"
        f"{E('user')} Muammo bo'lsa admin bilan bog'laning: @{escape(s['admin_username'])}"
    )


def home_text(user, balance: int | None, s: dict) -> str:
    """Compact header card. `user` is the aiogram User (name, username, id)."""
    who = f"@{escape(user.username)}" if user.username else f"<b>{escape(user.first_name or 'do‘st')}</b>"
    bal = f"<b>{uzs(balance)}</b>" if balance is not None else "—"
    prem = [s.get(k) for k in ("premium_1m_price", "premium_3m_price", "premium_6m_price", "premium_12m_price") if s.get(k)]
    prices = f"{E('star')} 1 Stars — <b>{stars_price(s)}</b>"
    if prem:
        prices += f"\n{E('premium')} Premium — <b>{uzs(min(prem))}</b> dan"
    return (
        f"{E('brand')} <b>{BRAND}</b>\n"
        "<i>Stars · Premium · Gift — tez va ishonchli</i>\n\n"
        f"{E('user')} Assalomu alaykum, {who}\n"
        f"{E('profile')} User ID: <code>{user.id}</code>\n"
        f"└ {E('wallet')} Balans: {bal}\n"
        f"<blockquote>{prices}</blockquote>"
    )


def profile_text(p: dict, w: dict) -> str:
    uname = f"@{escape(p['tg_username'])}" if p["tg_username"] else "—"
    return (
        f"{E('profile')} <b>Profil</b>\n\n"
        f"├ Ism: <b>{escape(p['first_name'] or 'Foydalanuvchi')}</b>\n"
        f"├ Username: {uname}\n"
        f"└ ID: <code>{p['telegram_id']}</code>\n\n"
        f"{E('wallet')} Balans: <b>{uzs(w['balance'])}</b>\n"
        f"{E('clock')} Kutilayotgan to'lovlar: <b>{w['pending_deposits']}</b>"
    )


def card_text(c: dict, amount: int, auto: bool = False) -> str:
    """`auto`: the backend matches the bank SMS to this exact amount, so no receipt is needed."""
    instr = f"\n\n{E('note')} {escape(c['instructions'])}" if c.get("instructions") else ""
    number = " ".join(c["card_number"][i:i + 4] for i in range(0, len(c["card_number"]), 4))
    if auto:
        tail = (f"<blockquote>{E('fire')} <b>Aynan {uzs(amount)}</b> o'tkazing — tiyinigacha.\n"
                f"{E('clock')} Pul tushishi bilan balans <b>avtomatik</b> to'ldiriladi, chek shart emas.</blockquote>")
    else:
        tail = f"{E('receipt')} To'lovni qilgach, <b>chekni</b> (rasm yoki PDF) shu chatga yuboring."
    return (
        f"{E('card')} <b>To'lov ma'lumotlari</b>\n\n"
        f"{E('bank')} Bank: <b>{escape(c['bank_name'])}</b>\n"
        f"{E('card')} Karta: <code>{number}</code>\n"
        f"{E('profile')} Egasi: <b>{escape(c['holder_name'])}</b>\n\n"
        f"{E('money')} To'lov summasi: <b>{uzs(amount)}</b>{instr}\n\n"
        + tail
    )


TASHKENT = ZoneInfo("Asia/Tashkent")


def payment_text(d: dict, then_order: bool = False) -> str:
    """Payment request screen (deposit from the API): number, exact amount, card, deadline."""
    start = datetime.fromisoformat(d["created_at"]).astimezone(TASHKENT)
    end = datetime.fromisoformat(d["expires_at"]).astimezone(TASHKENT)
    minutes = max(1, round((end - start).total_seconds() / 60))
    if d.get("auto_confirm"):
        asked = d.get("requested_amount")
        not_round = f" ({uzs(asked)} emas!)" if asked and asked != d["amount"] else ""
        exact = (f"\n\n{E('fire')} <b>DIQQAT: aynan {uzs(d['amount'])} o'tkazing{not_round}</b>\n"
                 f"Summani nusxalash uchun bosing: <code>{d['amount']}</code>\n"
                 f"Boshqa summa o'tkazilsa, balans avtomatik to'lmaydi.")
        how = "Pul tushishi bilan balans o'zi to'ldiriladi. Tugmani bosish shart emas."
    else:
        exact = ""
        how = "To'lov amalga oshirilgach, quyidagi tugmani bosing. Chek rasmini yuborsangiz, tezroq tasdiqlanadi."
    if then_order:
        how = "Pul o'tkazgach, «To'lovni tekshirish» tugmasini bosing — Premium buyurtmangiz rasmiylashtiriladi."
    number = " ".join(d["card_number"][i:i + 4] for i in range(0, len(d["card_number"]), 4))
    return (
        f"{E('ok')} <b>To'lov so'rovi yaratildi!</b>\n\n"
        f"{E('orders')} Buyurtma: <code>{d['number']}</code>\n"
        f"{E('money')} Miqdori: <b>{uzs(d['amount'])}</b>\n\n"
        f"{E('card')} To'lov uchun karta:\n<code>{number}</code>\n"
        f"{E('profile')} {escape(d['holder_name'])} · {escape(d['bank_name'])}{exact}\n\n"
        f"{E('clock')} {how}\n\n"
        f"{E('ban')} <b>Muddat: {start:%H:%M:%S} — {end:%H:%M:%S} (Toshkent)</b>\n"
        f"Aniq {minutes} daqiqa. Undan keyin <b>avtomatik bekor qilinadi!</b>"
    )


class _Status(dict):
    """status -> (slot, label); rendered on lookup so premium emoji from /theme apply immediately."""
    def __getitem__(self, key):
        slot, label = super().__getitem__(key)
        return f"{E(slot)} {label}"


STATUS_UZ = _Status(pending=("clock", "Kutilmoqda"), under_review=("search", "Ko'rib chiqilmoqda"),
                    approved=("ok", "Tasdiqlangan"), rejected=("no", "Rad etilgan"), cancelled=("ban", "Bekor qilingan"), expired=("ban", "Muddati tugagan"))

ERR_UZ = {
    "amount_out_of_range": "Summa ruxsat etilgan oraliqdan tashqarida.",
    "card_limits": "Bu karta uchun summa chegarasidan tashqarida.",
    "card_unavailable": "Bu karta hozir mavjud emas.",
    "too_many_open": "Sizda juda ko'p yakunlanmagan to'lovlar bor.",
    "bad_receipt": "Chek fayli yaroqsiz (JPG, PNG, WEBP yoki PDF, 5 MB gacha).",
    "invalid_state": "Bu amal hozirgi holatda mumkin emas.",
    "network": "Server vaqtincha mavjud emas. Birozdan so'ng urinib ko'ring.",
    "invalid_recipient": "Username noto'g'ri yoki foydalanuvchiga tegishli emas.",
    "recipient_unconfirmed": "Username tekshirilmadi. Tasdiqlang.",
    "invalid_quantity": "Miqdor ruxsat etilgan oraliqdan tashqarida.",
    "insufficient_funds": "Balans yetarli emas.",
    "gift_unavailable": "Bu gift hozir mavjud emas.",
    "price_not_configured": "Bu muddat narxi hali belgilanmagan. Admin bilan bog'laning.",
    "idempotency_conflict": "Bu so'rov allaqachon boshqa ma'lumot bilan yuborilgan. Qaytadan boshlang.",
    "deposit_expired": "To'lov so'rovi muddati tugagan. Yangi so'rov yarating.",
    "not_found": "Topilmadi.",
    "invalid_theme":"Bu emoji yoki stiker saqlanmadi (noto'g'ri ID).",
}


def error_text(code: str) -> str:
    return f"{E('warn')} " + ERR_UZ.get(code, "Xatolik yuz berdi. Keyinroq urinib ko'ring.")


ORDER_STATUS_UZ = _Status(processing=("clock", "Jarayonda"), manual_processing=("work", "Bajarilmoqda"),
                          completed=("ok", "Muvaffaqiyatli"), failed=("no", "Bajarilmadi · pul qaytarildi"))


def order_title(o: dict) -> str:
    if o["kind"] == "stars":
        return f"{o['quantity']} Stars"
    if o["kind"] == "premium":
        return f"Premium {o['months']} oy"
    return f"Gift: {o['gift_name']}"


def order_card(o: dict) -> str:
    """The single order message the customer watches; the bot edits it in place as the status changes."""
    head = {"completed": f"{E('ok')} <b>Buyurtma muvaffaqiyatli bajarildi!</b>",
            "failed": f"{E('no')} <b>Buyurtma bajarilmadi</b>"}.get(o["status"], f"{E('ok')} <b>Buyurtma qabul qilindi!</b>")
    body = (f"{E('receipt')} {escape(order_title(o))} → <b>@{escape(o['recipient_username'])}</b>\n"
            f"{E('money')} To'landi: <b>{uzs(o['total_price'])}</b>\n"
            f"Holat: {ORDER_STATUS_UZ[o['status']]}")
    tail = {"processing": "\n\nYetkazilmoqda, bir necha soniya kuting…",
            "manual_processing": "\n\nBuyurtmangiz tez orada yetkaziladi.",
            "failed": "\n\nPul hisobingizga qaytarildi."}.get(o["status"], "")
    if o["status"] == "failed" and o.get("failure_reason") == "TON yetarli emas":
        tail += f"\n{E('warn')} TON yetarli emas, admin bilan bog'laning."

    return f"{head}\n\n{body}{tail}"


def premium_admin_message(o: dict) -> str:
    """Ready-made text that opens in the customer's chat with the admin (they only press send)."""
    return (f"Assalomu alaykum! Men {o['months']} oylik Telegram Premium sotib oldim.\n"
            f"Buyurtma: #{str(o['id'])[:8]}\n"
            f"Premium ulanadigan akkaunt: @{o['recipient_username']}\n"
            f"To'langan: {uzs(o['total_price'])}")


def premium_contact_card(o: dict, admin_username: str) -> str:
    return (f"{E('ok')} <b>To'lov qabul qilindi!</b>\n\n"
            f"{E('premium')} <b>Telegram Premium — {o['months']} oy</b>\n"
            f"<blockquote>{E('user')} Akkaunt: <b>@{escape(o['recipient_username'])}</b>\n"
            f"{E('money')} To'landi: <b>{uzs(o['total_price'])}</b>\n"
            f"{E('receipt')} Buyurtma: <code>#{str(o['id'])[:8]}</code></blockquote>\n\n"
            f"Premium'ni ulash uchun admin bilan bog'laning: <b>@{escape(admin_username)}</b>\n"
            f"Pastdagi tugmani bosing — xabar tayyor yozilgan, faqat yuborasiz.")


MEDALS = {1: "gold", 2: "silver", 3: "bronze"}


def _top_row(r: dict) -> str:
    place = E(MEDALS[r["rank"]]) if r["rank"] in MEDALS else f"{E('medal')} <b>#{r['rank']}</b>"
    you = f" {E('fire')} <i>siz</i>" if r.get("me") else ""
    stars = f" · {E('star')} {r['stars']}" if r.get("stars") else ""
    return (f"{place} <b>{escape(r['name'])}</b>{you}\n"
            f"└ {E('money')} <b>{uzs(r['spent'])}</b> · {E('receipt')} {r['orders']} ta{stars}")


def top_text(data: dict) -> str:
    """Top buyers by money spent on completed orders; only people who actually bought appear.
    Every icon is a theme slot, so /theme can turn all of them into premium emoji."""
    rows = data.get("top") or []
    head = (f"{E('crown')} <b>TOP XARIDORLAR</b> {E('crown')}\n"
            f"<i>Eng faol mijozlarimiz · bajarilgan buyurtmalar bo'yicha</i>")
    podium = [_top_row(r) for r in rows]
    for rank in range(len(rows) + 1, 4):  # keep the podium full: empty places invite the next buyer
        podium.append(f"{E(MEDALS[rank])} <i>Bo'sh o'rin — sizniki bo'lishi mumkin!</i>")
    body = "<blockquote>" + "\n\n".join(podium) + "</blockquote>"

    t = data.get("totals") or {}
    stats = ""
    if t.get("buyers"):
        stats = (f"\n\n{E('chart')} <b>Umumiy natija</b>\n"
                 f"{E('profile')} Xaridorlar: <b>{t['buyers']}</b> · {E('receipt')} Buyurtmalar: <b>{t['orders']}</b>\n"
                 f"{E('money')} Aylanma: <b>{uzs(t['spent'])}</b>"
                 + (f" · {E('star')} <b>{t['stars']:,}</b>".replace(",", " ") if t.get("stars") else ""))

    me = data.get("me")
    if me is None:
        tail = f"\n\n{E('rocket')} Siz hali reytingda yo'qsiz. Birinchi xaridni qiling va podiumga chiqing!"
    elif me["rank"] == 1:
        tail = f"\n\n{E('crown')} Siz <b>1-o'rindasiz!</b> Taxtni bo'shatmang {E('fire')}"
    else:
        ahead = next((r for r in rows if r["rank"] == me["rank"] - 1), None)
        gap = f" · {uzs(ahead['spent'] - me['spent'] + 1)} yetmayapti" if ahead else ""
        tail = f"\n\n{E('medal')} Sizning o'rningiz: <b>#{me['rank']}</b>{gap}\n{E('rocket')} Yuqoriga chiqing!"
    return f"{head}\n\n{body}{stats}{tail}"


def orders_text(items: list[dict]) -> str:
    if not items:
        return f"{E('orders')} <b>Buyurtmalarim</b>\n\nHali buyurtmalar yo'q. Birinchi xaridingizni qiling!"
    lines = [f"{ORDER_STATUS_UZ[o['status']]}\n└ <b>{escape(order_title(o))}</b> → @{escape(o['recipient_username'])}"
             f" · {uzs(o['total_price'])}" for o in items[:10]]
    return f"{E('orders')} <b>Oxirgi buyurtmalar</b>\n\n" + "\n\n".join(lines)


def deposits_text(items: list[dict]) -> str:
    if not items:
        return f"{E('receipt')} <b>Depozitlarim</b>\n\nHali to'lovlar yo'q."
    lines = [f"{STATUS_UZ[d['status']]} — <b>{uzs(d['amount'])}</b>" for d in items[:10]]
    return f"{E('receipt')} <b>Oxirgi to'lovlar</b>\n\n" + "\n".join(lines)


def recipient_line(r: dict) -> str:
    if r["state"] == "verified":
        return f"{E('ok')} @{escape(r['username'])} — {escape(r['display_name'])}"
    return (f"{E('warn')} @{escape(r['username'])} — Telegram orqali tasdiqlab bo'lmadi. "
            "Username to'g'riligiga o'zingiz ishonch hosil qiling.")



def referral_text(d: dict, link: str) -> str:
    goal = d["goal"]
    lines = [f"{E('invite')} <b>Do'stlarni taklif qiling — sovg'a oling!</b>\n",
             f"Havolangiz orqali <b>{goal} ta do'stingiz</b> botga kirib, gift, Stars yoki Premium sotib olsa, "
             f"bot sizga <b>Telegram gift</b> yuboradi.\n",
             f"{E('chart')} Hisoblangan do'stlar: <b>{d['progress']}/{goal}</b>",
             f"{E('user')} Taklif qilinganlar: <b>{d['invited']}</b>",
             f"{E('gift')} Olingan sovg'alar: <b>{d['rewards_sent']}</b>"]
    if d.get("rewards_pending"):
        lines.append(f"{E('clock')} Yuborilishi kutilayotgan sovg'a: <b>{d['rewards_pending']}</b>")
    if d.get("friends"):
        lines.append("\n<b>Do'stlaringiz:</b>")
        lines += [f"{E('ok') if f['qualified'] else E('clock')} {escape(f['name'])}" for f in d["friends"][:10]]
    lines.append(f"\n{E('copy')} <b>Sizning havolangiz:</b>\n<code>{escape(link)}</code>")
    lines.append("\n└ Referal hisoblanishi uchun do'stingiz botdan foydalanishi kerak, ya'ni gift yoki Stars "
                 "sotib olishi kerak.")
    return "\n".join(lines)
