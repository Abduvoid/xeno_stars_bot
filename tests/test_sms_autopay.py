"""Auto-confirmation of deposits from forwarded bank SMS (apps/payments/sms.py + services.ingest_sms)."""
import pytest
from rest_framework.test import APIClient

from apps.payments import sms
from apps.payments.models import BankSms, Deposit
from apps.wallet.models import Wallet
from conftest import client_for

URL = "/api/payments/sms/{}/"
SECRET = "s3cret-token-123"


def balance(u):
    w = Wallet.objects.filter(user=u).first()
    return w.balance if w else 0


@pytest.fixture
def auto(settings):
    settings.SMS_WEBHOOK_SECRET = SECRET
    settings.SMS_SENDERS = ["kapitalbank"]
    settings.SMS_AUTO_MAX = 2_000_000
    return settings


def topup(user, card, amount=10_000):
    r = client_for(user).post("/api/wallet/topup/", {"card_id": card.id, "amount": amount}, format="json")
    assert r.status_code == 201, r.data
    return r.data


def send(text, sender="Kapitalbank", token=SECRET, stamp="1"):
    return APIClient().post(URL.format(token), {"from": sender, "text": text, "receivedStamp": stamp}, format="json")


def credit_sms(amount, last4="1234"):
    n = f"{amount:,}".replace(",", " ")
    return f"Popolnenie: {n}.00 UZS, Karta *{last4}, 09.12.26 11:30. Balans: 1 250 000.00 UZS"


# ---------------------------------------------------------------- parser
@pytest.mark.parametrize("text,direction,amount,last4", [
    ("Popolnenie: 10 037.00 UZS, Karta *5939, 09.12.26 11:30. Balans: 1 250 000.00 UZS", "credit", 10037, "5939"),
    ("Пополнение 10037,00 сум карта ****5939 Баланс 99 000,00 сум", "credit", 10037, "5939"),
    ("Kartangizga 10 037 so'm tushdi. Qoldiq: 500 000 so'm", "credit", 10037, None),
    ("Popolnenie 1,000,000.00 UZS *5939", "credit", 1000000, "5939"),
    ("Popolnenie 5.000 UZS", "credit", 5000, None),
    ("Oplata 25 000.00 UZS, Karta *5939. Balans 1 000.00 UZS", "debit", 25000, "5939"),
    ("Popolnenie 10 037.50 UZS", "credit", None, None),  # tiyin: never one of our amounts
    ("Kod: 123456. Hech kimga bermang", "unknown", None, None),
    # Real SMS from sender 5800 for an incoming transfer to the owner's card (2026-12-10).
    ("Kartaga o'tkazma: UB VISA TO UZCARD, UZ,10.12.26 15:30,karta ***5939. Miqdor:1000.00 UZS Qoldiq:279080.06 UZS",
     "credit", 1000, "5939"),
    ("Kartaga o‘tkazma: UB VISA TO UZCARD, UZ,10.12.26 15:30,karta ***5939. Miqdor:10347.00 UZS Qoldiq:279080.06 UZS",
     "credit", 10347, "5939"),
    # Real SMS from 5800 for an outgoing transfer from the owner's card.
    ("To'lov: UZCARD TO VISA, UZ,10.12.26 15:33,karta ***5939. Miqdor:10000.00 UZS Qoldiq:269080.06 UZS",
     "debit", 10000, "5939"),
    # Real Uzum Bank app notifications (title + text), 2026-12-11. Balance ("Mavjud") is never the amount.
    ("Karta to‘ldirildi 1 000 UZS, *3260 karta, ABDUVOID ESHBOYEV. Mavjud: 11 845,74 UZS", "credit", 1000, "3260"),
    ("O‘tkazma yuborildi 1 000 UZS, *3260 karta, P2P VISAUZUM TO UZCARD. Mavjud: 10 845,74 UZS", "debit", 1000, "3260"),
])
def test_parser(text, direction, amount, last4):
    p = sms.parse(text)
    assert (p.direction, p.amount, p.card_last4) == (direction, amount, last4)


@pytest.mark.parametrize("space", ["\u00a0", "\u202f", "\u2009"])
def test_unusual_digit_group_spaces(space):
    p = sms.parse(f"Karta to‘ldirildi 12{space}500 UZS, *3260 karta, X. Mavjud: 1{space}845,74 UZS")
    assert (p.direction, p.amount, p.card_last4) == ("credit", 12500, "3260")


def test_balance_is_never_taken_as_amount():
    assert sms.parse("Popolnenie karta *5939. Balans: 777 000.00 UZS").amount is None


# ---------------------------------------------------------------- off by default
def test_off_without_config(user, card):
    d = topup(user, card)
    assert d["amount"] == 10_000 and d["auto_confirm"] is False
    assert send(credit_sms(10_000)).status_code == 403  # no secret configured -> endpoint closed
    assert APIClient().get("/api/public/settings/").data.get("auto_deposit") in (False, None)


# ---------------------------------------------------------------- happy path
def test_unique_amount_and_auto_credit(auto, user, card):
    d = topup(user, card)
    assert d["amount"] == 10_000 and d["requested_amount"] == 10_000 and d["auto_confirm"] is True  # round when free
    r = send(credit_sms(d["amount"]))
    assert r.status_code == 200 and r.data["status"] == "matched"
    assert balance(user) == d["amount"]
    assert Deposit.objects.get(public_id=d["id"]).status == Deposit.Status.APPROVED
    # The phone retries the same SMS: no second credit.
    assert send(credit_sms(d["amount"])).data["status"] == "duplicate"
    assert balance(user) == d["amount"]


def test_open_deposits_get_different_amounts(auto, user, other, card):
    amounts = {topup(u, card)["amount"] for u in (user, user, user, other, other)}
    assert len(amounts) == 5


def test_receipt_already_sent_still_matches(auto, user, card, png):
    d = topup(user, card)
    client_for(user).post(f"/api/wallet/deposits/{d['id']}/receipt/", {"receipt": png}, format="multipart")
    assert send(credit_sms(d["amount"])).data["status"] == "matched"
    assert balance(user) == d["amount"]


# ---------------------------------------------------------------- never credits on doubt
def test_bad_token(auto, user, card):
    d = topup(user, card)
    assert send(credit_sms(d["amount"]), token="wrong").status_code == 403
    assert balance(user) == 0 and not BankSms.objects.exists()


def test_unknown_sender_ignored(auto, user, card):
    d = topup(user, card)
    assert send(credit_sms(d["amount"]), sender="+998901234567").data["status"] == "ignored"
    assert balance(user) == 0


def test_wrong_amount_goes_to_review(auto, user, card):
    d = topup(user, card)
    assert send(credit_sms(9_500)).data["status"] == "review"  # paid a different sum than requested
    assert balance(user) == 0
    assert Deposit.objects.get(public_id=d["id"]).status == Deposit.Status.PENDING


def test_wrong_card_goes_to_review(auto, user, card):
    d = topup(user, card)
    assert send(credit_sms(d["amount"], last4="0000")).data["status"] == "review"
    assert balance(user) == 0


def test_debit_sms_ignored(auto, user, card):
    d = topup(user, card)
    n = f"{d['amount']:,}".replace(",", " ")
    assert send(f"Oplata {n}.00 UZS, Karta *1234").data["status"] == "ignored"
    assert balance(user) == 0


def test_above_cap_goes_to_review(auto, user, card):
    auto.SMS_AUTO_MAX = 50_000
    d = topup(user, card, 100_000)
    assert send(credit_sms(d["amount"])).data["status"] == "review"
    assert balance(user) == 0


def test_cancelled_deposit_not_matched(auto, user, card):
    d = topup(user, card)
    client_for(user).post(f"/api/wallet/deposits/{d['id']}/cancel/")
    assert send(credit_sms(d["amount"])).data["status"] == "review"
    assert balance(user) == 0


def test_admin_sms_log(auto, user, staff, card):
    d = topup(user, card)
    send(credit_sms(d["amount"]))
    assert client_for(user).get("/api/admin/sms/").status_code == 403
    r = client_for(staff).get("/api/admin/sms/")
    assert r.status_code == 200 and r.data["results"][0]["status"] == "matched"
    assert str(r.data["results"][0]["deposit_id"]) == str(d["id"])


def real_5800(amount, last4="1234"):
    return (f"Kartaga o'tkazma: UB VISA TO UZCARD, UZ,10.12.26 15:30,karta ***{last4}. "
            f"Miqdor:{amount}.00 UZS Qoldiq:279080.06 UZS")


def test_real_5800_sms_credits_the_matching_deposit(settings, user, card):
    settings.SMS_WEBHOOK_SECRET, settings.SMS_SENDERS, settings.SMS_AUTO_MAX = SECRET, ["5800"], 2_000_000
    d = topup(user, card)
    r = send(real_5800(d["amount"], card.card_number[-4:]), sender="5800")
    assert r.data["status"] == "matched"
    assert balance(user) == d["amount"]


def test_round_amount_is_used_until_another_open_payment_needs_it(auto, user, other, card):
    first = topup(user, card, 20_000)
    second = topup(other, card, 20_000)
    assert first["amount"] == 20_000
    assert 20_001 <= second["amount"] <= 20_999  # same card, same round amount still open: this one is made unique
    assert send(credit_sms(20_000)).data["status"] == "matched"
    assert balance(user) == 20_000 and balance(other) == 0
    third = topup(other, card, 20_000)  # the first is paid, so the round amount is free again
    assert third["amount"] == 20_000


def test_admin_adjustment_notifies_the_customer(user):
    from apps.notifications.models import Notification
    from conftest import client_for as cf
    from apps.users.models import User
    admin = User.objects.create(username="adm1", telegram_id=4242, is_staff=True, is_superuser=True)
    r = cf(admin).post(f"/api/admin/users/{user.pk}/adjust/",
                       {"amount": 50_000, "reason": "Chek bo'yicha", "idempotency_key": "adj-key-0001"}, format="json")
    assert r.status_code == 201 and balance(user) == 50_000
    n = Notification.objects.filter(user=user).order_by("-id").first()
    assert n is not None and "50 000" in n.text and "qo'shildi" in n.text and "Admin" not in n.text and "Izoh" not in n.text
    again = cf(admin).post(f"/api/admin/users/{user.pk}/adjust/",
                           {"amount": 50_000, "reason": "Chek bo'yicha", "idempotency_key": "adj-key-0001"}, format="json")
    assert again.status_code == 200 and balance(user) == 50_000  # same key: no second credit, no second message


def test_admin_gets_a_success_report_with_todays_totals(auto, user, other, card):
    from apps.notifications.models import Notification
    auto.ADMIN_TELEGRAM_ID = "999"
    a = topup(user, card, 20_000)
    send(credit_sms(a["amount"]), stamp="a")
    b = topup(other, card, 30_000)
    send(credit_sms(b["amount"]), stamp="b")
    reports = list(Notification.objects.filter(kind="deposit_done").order_by("id"))
    assert len(reports) == 2 and all(n.chat_id == 999 for n in reports)
    assert "balans to'ldirdi" in reports[0].text and "20 000 so'm" in reports[0].text and "Muvaffaqiyatli" in reports[0].text
    assert "avtomatik" in reports[0].text
    assert "Bugun jami: <b>2 ta · 50 000 so'm" in reports[1].text
    send(credit_sms(b["amount"]), stamp="b")  # the phone re-sends the same SMS: no second report
    assert Notification.objects.filter(kind="deposit_done").count() == 2


CARDXABAR = ("\U0001f7e2 Perevod na kartu\n➕ 1 000.00 UZS\n\U0001f4b3 ***5939\n\U0001f4cd UB VISA TO UZCARD, UZ\n"
             "\U0001f553 12.12.26 13:36\n\U0001f4b5 242 907.06 UZS")
SAME_AS_SMS = ("Kartaga o'tkazma: UB VISA TO UZCARD, UZ,12.12.26 13:36,karta ***5939. Miqdor:1000.00 UZS "
               "Qoldiq:242907.06 UZS")


def test_cardxabar_message_is_read():
    p = sms.parse(CARDXABAR)
    assert (p.direction, p.amount, p.card_last4) == ("credit", 1000, "5939")
    assert p.txn_key() == sms.parse(SAME_AS_SMS).txn_key() == "credit|5939|1000|242907.06|12.12.26 13:36"


def test_one_operation_from_two_sources_is_counted_once(auto, user, other, card, settings):
    from apps.payments import services
    from apps.payments.models import BankSms
    settings.SMS_SENDERS = ["5800", "cardxabar"]
    first = services.create_deposit(user, card.pk, 10000)
    assert services.ingest_sms("5800", SAME_AS_SMS.replace("1000.00", "10000.00").replace("5939", first.card.card_number[-4:])).status == "matched"
    second = services.create_deposit(other, card.pk, 10000)  # a new request for the same amount must not be paid by the echo
    assert services.ingest_sms("cardxabar", CARDXABAR.replace("1 000.00", "10 000.00").replace("5939", first.card.card_number[-4:])) is None
    second.refresh_from_db()
    assert second.status == second.Status.PENDING and BankSms.objects.count() == 1
