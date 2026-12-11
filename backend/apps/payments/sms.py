"""Parse a forwarded bank SMS into (direction, amount, card_last4).

The parser is deliberately conservative: anything it is not sure about is returned as
direction="unknown" / amount=None, and the caller then leaves the deposit for an admin.
It was written WITHOUT a real Kapitalbank sample; tighten SMS_CREDIT_WORDS etc. once one is available.
"""
import re
from dataclasses import dataclass

# Words that mark money coming IN / going OUT (uz latin, uz cyrillic, ru, en).
CREDIT_WORDS = (
    "popolnenie", "пополнение", "zachislenie", "зачисление", "postuplenie", "поступление", "perevod na kartu",
    "kirim", "tushum", "tushdi", "kelib tushdi", "o'tkazma keldi", "hisobingizga", "kartangizga", "credit",
    "incoming", "received", "кирим",
    "karta to'ldirildi",  # Uzum Bank app notification on an incoming transfer: "Karta to'ldirildi 1 000 UZS, *3260 karta, ..."
    "kartaga o'tkazma",  # 5800 (UZCARD) on an incoming transfer: "Kartaga o'tkazma: ... Miqdor:1000.00 UZS"
)
DEBIT_WORDS = (
    "spisanie", "списание", "oplata", "оплата", "pokupka", "покупка", "snyatie", "снятие", "chiqim", "yechildi",
    "to'lov qilindi", "debit", "purchase", "payment", "perevod s karty", "чиқим",
    "o'tkazma yuborildi",  # Uzum Bank app notification on an outgoing transfer: "O'tkazma yuborildi 1 000 UZS, *3260 karta, ..."
    "to'lov:",  # 5800 (UZCARD) on an outgoing payment/transfer: "To'lov: UZCARD TO VISA ... Miqdor:10000.00 UZS"
)
# Everything after these words is the remaining balance, never the transfer amount.
BALANCE_WORDS = ("mavjud", "balans", "баланс", "ostatok", "остаток", "qoldiq", "қолдиқ", "available", "dostupno", "доступно")

_CURRENCY = r"(?:uzs|so['‘’`]?m|sum|сум|сўм)"
_NUMBER = r"\d{1,3}(?:[  .,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
_AMOUNT_RE = re.compile(rf"(?:({_NUMBER})\s*{_CURRENCY})|(?:{_CURRENCY}\s*({_NUMBER}))", re.I)
_CARD_RE = re.compile(r"(?:\*{1,}|x{2,}|•+|karta\s*|card\s*|карта\s*)(\d{4})\b", re.I)


@dataclass
class ParsedSms:
    direction: str            # "credit" | "debit" | "unknown"
    amount: int | None        # whole UZS; None when absent or has non-zero tiyin
    card_last4: str | None


def _to_int(raw: str) -> int | None:
    s = raw.replace(" ", " ").strip()
    m = re.match(r"^(.*?)[.,](\d{1,2})$", s)
    frac = "0"
    # "100 000.00" / "100000,50" -> decimal part; "100.000" / "1,000" (3 digits) is a thousands group.
    if m and not re.search(r"[ .,]\d{3}$", s):
        s, frac = m.group(1), m.group(2)
    if int(frac) != 0:
        return None  # tiyin: not a payment we generated (unique amounts are whole so'm)
    digits = re.sub(r"[ .,]", "", s)
    return int(digits) if digits.isdigit() else None


def parse(text: str) -> ParsedSms:
    text = re.sub(r"[‘’`ʻʼ]", "'", text or "")
    text = re.sub(r"[\u00a0\u2007\u2009\u202f\u2002-\u200a]", " ", text)  # app notifications group digits with odd spaces
    low = text.lower()
    cut = min((i for i in (low.find(w) for w in BALANCE_WORDS) if i >= 0), default=len(low))
    head = text[:cut]
    credit = any(w in low for w in CREDIT_WORDS)
    debit = any(w in low for w in DEBIT_WORDS)
    direction = "credit" if credit and not debit else "debit" if debit and not credit else "unknown"
    m = _AMOUNT_RE.search(head)
    amount = _to_int(m.group(1) or m.group(2)) if m else None
    card = _CARD_RE.search(text or "")
    return ParsedSms(direction, amount, card.group(1) if card else None)
