"""Market notification texts (icons come from the admin's /theme)."""
from html import escape

from apps.dashboard.theme import emoji as E
from apps.notifications.messages import uzs


def who(u) -> str:
    return f"@{escape(u.tg_username)}" if u.tg_username else escape(u.first_name or "Foydalanuvchi")


def _nft(x) -> str:
    return f'<a href="https://t.me/nft/{escape(x.gift_name)}">{escape(x.title)} #{x.number}</a>'


def _person(label, u) -> str:
    return f"{E('profile')} {label}: <b>{who(u)}</b> · ID <code>{u.telegram_id}</code>"


def _payer(x) -> str:
    return "sotuvchidan" if x.fee_payer == "seller" else "xaridordan"


def _transfer(x) -> str:
    if not x.transfer_stars:
        return ""
    who_pays = f"xaridor (+{uzs(x.transfer_cost)})" if x.transfer_payer == "buyer" else "sotuvchi"
    return f"\n{E('star')} O'tkazish to'lovi {x.transfer_stars} Stars: <b>{who_pays}</b>"


def _money(x) -> str:
    return (f"{E('money')} Narxi: <b>{uzs(x.price)}</b>\n"
            f"{E('receipt')} Komissiya: <b>{uzs(x.fee)}</b> ({x.fee_percent}%, {_payer(x)})\n"
            f"{E('card')} Xaridor to'ladi: <b>{uzs(x.buyer_total)}</b>\n"
            f"{E('wallet')} Sotuvchiga: <b>{uzs(x.seller_amount)}</b>" + _transfer(x))


def admin_listed(x):
    return (f"{E('gift')} <b>NFT SOTUVGA QO'YILDI</b>\n\n{E('gift')} {_nft(x)}\n{_person('Sotuvchi', x.seller)}\n\n"
            f"{E('money')} Narxi: <b>{uzs(x.price)}</b>\n{E('receipt')} Komissiya {x.fee_percent}% — {_payer(x)}" + _transfer(x))


def admin_sold(x):
    return (f"{E('fire')} <b>NFT SOTILDI</b> — o'tkazish kutilmoqda\n\n{E('gift')} {_nft(x)}\n"
            f"{_person('Sotuvchi', x.seller)}\n{_person('Xaridor', x.buyer)}\n\n{_money(x)}")


def admin_done(x, how):
    return (f"{E('ok')} <b>NFT BITIMI YAKUNLANDI</b> ({escape(how)})\n\n{E('gift')} {_nft(x)}\n"
            f"{_person('Sotuvchi', x.seller)}\n{_person('Xaridor', x.buyer)}\n\n{_money(x)}")


def _seller_transfer(x) -> str:
    if not x.transfer_stars:
        return ""
    paid = (f" Uni xaridor qopladi: {uzs(x.transfer_cost)} summangizga qo'shilgan." if x.transfer_payer == "buyer" else "")
    return f"\n\n{E('star')} O'tkazishda Telegram {x.transfer_stars} Stars oladi.{paid}"


def seller_sold(x):
    return (f"{E('fire')} <b>NFT'ingiz sotildi!</b>\n\n{E('gift')} {_nft(x)}\n"
            f"Sotib oldi: <b>@{escape(x.buyer.tg_username)}</b>\n\n"
            f"{E('work')} <b>Endi NFT'ni shu username'ga o'tkazing:</b> @{escape(x.buyer.tg_username)}\n\n"
            f"{E('clock')} NFT o'tgani tasdiqlangach, balansingizga <b>{uzs(x.seller_amount)}</b> qo'shiladi "
            f"va uni yechib olishingiz mumkin. O'tkazgach, Mini App'dagi «Tekshirish» tugmasini bosing." + _seller_transfer(x))


def buyer_paid(x):
    return (f"{E('ok')} <b>To'lov qabul qilindi</b>\n\n{E('gift')} {_nft(x)}\n{E('money')} <b>{uzs(x.buyer_total)}</b>\n\n"
            f"{E('clock')} Sotuvchi NFT'ni sizga o'tkazadi. Olganingizdan keyin Mini App'da «Qabul qildim»ni bosing. "
            f"Pulingiz shu paytgacha himoyada turadi.")


def seller_paid_out(x):
    return (f"{E('ok')} <b>Balansingizga pul qo'shildi!</b>\n\n{E('gift')} {_nft(x)}\n"
            f"{E('money')} <b>+{uzs(x.seller_amount)}</b>\n\n{E('wallet')} Uni Mini App'da yechib olishingiz mumkin.")


def buyer_done(x):
    return f"{E('ok')} <b>Bitim yakunlandi.</b> {_nft(x)} sizniki!"


def buyer_refunded(x):
    return (f"{E('no')} Bitim bekor qilindi: {_nft(x)}\n"
            f"{E('money')} <b>{uzs(x.buyer_total)}</b> hisobingizga qaytarildi.")


def seller_refunded(x):
    return f"{E('no')} Bitim bekor qilindi va pul xaridorga qaytarildi: {_nft(x)}"


def admin_withdrawal(w):
    card = " ".join(w.card_number[i:i + 4] for i in range(0, len(w.card_number), 4))
    return (f"{E('bank')} <b>PUL YECHIB OLISH</b>\n\n{_person('Kim', w.user)}\n{E('money')} Summa: <b>{uzs(w.amount)}</b>\n"
            f"{E('card')} Karta: <code>{card}</code>\n\n{E('work')} Pulni o'tkazgach, admin panelda «To'landi» deb belgilang.")


def withdrawal_paid(w):
    return f"{E('ok')} <b>{uzs(w.amount)}</b> kartangizga (****{w.card_number[-4:]}) o'tkazildi."


def withdrawal_rejected(w):
    return f"{E('no')} Pul yechish so'rovi rad etildi. <b>{uzs(w.amount)}</b> balansingizga qaytarildi."
