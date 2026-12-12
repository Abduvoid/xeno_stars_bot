"""NFT marketplace money rules:
  * the buyer's money is HELD from purchase until the NFT is confirmed moved (buyer, admin, or seen on the buyer's
    profile); only then is the seller credited. Refunds are an admin decision;
  * every debit/credit has a fixed idempotency key, so nothing can be paid or refunded twice;
  * only sale earnings can be withdrawn (never deposits), and never more than the balance.
"""
import re

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from apps.dashboard import store
from apps.notifications.services import notify_admin, notify_user
from apps.wallet import services as wallet
from apps.wallet.errors import InvalidAmount, InvalidState, ServiceError
from apps.wallet.models import Wallet, WalletTransaction as Tx
from . import messages as msg
from . import nfts
from .models import Listing, Withdrawal

S = Listing.Status
MAX_PRICE = 10 ** 10


def fee_percent() -> int:
    pct = store.require_int("nft_fee_percent")
    if not 0 <= pct < 100:
        raise ServiceError("nft_fee_percent must be 0..99", "price_not_configured", 409)
    return pct


def amounts(price: int, payer: str, pct: int) -> tuple[int, int, int]:
    """(fee, buyer pays, seller gets)"""
    fee = price * pct // 100
    return (fee, price, price - fee) if payer == "seller" else (fee, price + fee, price)


def transfer_fee() -> tuple[int, int]:
    """(Stars Telegram charges for a transfer, their price in so'm) from the admin's settings; (0, 0) if unset."""
    stars = store.get_int("nft_transfer_stars") or 0
    return (stars, stars * store.require_int("stars_unit_price")) if stars else (0, 0)


def _owns(user, gift_name) -> dict | None:
    return next((n for n in nfts.user_nfts(user, fresh=True) if n["name"] == gift_name), None)


def create_listing(user, gift_name, price, fee_payer, transfer_payer="seller") -> Listing:
    if type(price) is not int or not 0 < price <= MAX_PRICE:
        raise InvalidAmount("Narx musbat butun son bo'lishi kerak")
    if fee_payer not in ("seller", "buyer"):
        raise ServiceError("fee_payer must be seller or buyer", "invalid_fee_payer")
    if transfer_payer not in ("seller", "buyer"):
        raise ServiceError("transfer_payer must be seller or buyer", "invalid_fee_payer")
    pct = fee_percent()
    n = _owns(user, str(gift_name))
    if n is None:
        raise ServiceError("Bu NFT profilingizda ko'rinmayapti", "nft_not_owned", 409)
    fee, total, gets = amounts(price, fee_payer, pct)  # our commission is on the price only
    stars, cost = transfer_fee()
    if transfer_payer == "buyer":
        total, gets = total + cost, gets + cost
    try:
        with transaction.atomic():
            x = Listing.objects.create(
                seller=user, gift_name=n["name"], title=n["title"], number=n["number"], model_name=n["model"],
                center_color=n["center_color"], edge_color=n["edge_color"], price=price, fee_payer=fee_payer,
                fee_percent=pct, fee=fee, buyer_total=total, seller_amount=gets,
                transfer_payer=transfer_payer, transfer_stars=stars, transfer_cost=cost)
            notify_admin("nft_listed", msg.admin_listed(x))
    except IntegrityError:
        raise InvalidState("Bu NFT allaqachon sotuvda")
    return x


def _locked(public_id) -> Listing:
    x = (Listing.objects.select_for_update(of=("self",)).select_related("seller", "buyer")
         .filter(public_id=public_id).first())
    if x is None:
        raise ServiceError("E'lon topilmadi", "not_found", 404)
    return x


def cancel_listing(user, public_id, admin=False) -> Listing:
    with transaction.atomic():
        x = _locked(public_id)
        if not admin and x.seller_id != user.pk:
            raise ServiceError("E'lon topilmadi", "not_found", 404)
        if x.status == S.CANCELLED:
            return x
        if x.status != S.ACTIVE:
            raise InvalidState("Bu e'lonni endi bekor qilib bo'lmaydi")
        x.status, x.closed_at = S.CANCELLED, timezone.now()
        x.save()
        return x


def buy(user, public_id, expected_total) -> Listing:
    if not user.tg_username:
        raise ServiceError("NFT olish uchun Telegram username kerak", "username_required", 409)
    x = Listing.objects.select_related("seller").filter(public_id=public_id).first()
    if x is None:
        raise ServiceError("E'lon topilmadi", "not_found", 404)
    if x.buyer_id == user.pk and x.status in (S.AWAITING, S.COMPLETED):
        return x  # repeated tap
    if x.seller_id == user.pk:
        raise ServiceError("O'zingizning NFT'ingizni sotib ololmaysiz", "own_listing", 409)
    if x.status != S.ACTIVE:
        raise InvalidState("Bu NFT sotib bo'lingan yoki sotuvdan olingan")
    if expected_total != x.buyer_total:
        raise ServiceError("Narx o'zgargan, sahifani yangilang", "price_changed", 409)
    if _owns(x.seller, x.gift_name) is None:  # network call: outside the money transaction
        cancel_listing(None, public_id, admin=True)
        raise ServiceError("Sotuvchida bu NFT endi yo'q", "nft_gone", 409)
    with transaction.atomic():
        x = _locked(public_id)
        if x.status != S.ACTIVE:
            raise InvalidState("Bu NFT sotib bo'lingan yoki sotuvdan olingan")
        wallet.debit(user, x.buyer_total, Tx.Type.PURCHASE, key=f"market:{x.public_id}:debit",
                     reference=str(x.public_id), description=f"NFT {x.gift_name}")
        x.buyer, x.status, x.sold_at = user, S.AWAITING, timezone.now()
        x.save()
        notify_user(x.seller, "nft_sold", msg.seller_sold(x))
        notify_user(user, "nft_bought", msg.buyer_paid(x))
        notify_admin("nft_sold", msg.admin_sold(x))
        return x


def complete(public_id, how, actor=None) -> Listing:
    """Release the held money to the seller."""
    with transaction.atomic():
        x = _locked(public_id)
        if x.status == S.COMPLETED:
            return x
        if x.status != S.AWAITING:
            raise InvalidState("Bitim o'tkazish bosqichida emas")
        wallet.credit(x.seller, x.seller_amount, Tx.Type.SALE, key=f"market:{x.public_id}:payout",
                      reference=str(x.public_id), description=f"NFT sold {x.gift_name}")
        x.status, x.closed_at = S.COMPLETED, timezone.now()
        x.save()
        if actor is not None:
            store.audit(actor, "market.complete", x)
        notify_user(x.seller, "nft_payout", msg.seller_paid_out(x))
        notify_user(x.buyer, "nft_done", msg.buyer_done(x))
        notify_admin("nft_done", msg.admin_done(x, how))
        return x


def confirm_received(user, public_id) -> Listing:
    if not Listing.objects.filter(public_id=public_id, buyer=user).exists():
        raise ServiceError("Bitim topilmadi", "not_found", 404)
    return complete(public_id, "xaridor tasdiqladi")


def verify_transfer(user, public_id) -> Listing:
    """Seller or buyer asks: has the NFT appeared on the buyer's profile? (It may be hidden there.)"""
    x = Listing.objects.select_related("buyer", "seller").filter(public_id=public_id).first()
    if x is None or user.pk not in (x.seller_id, x.buyer_id):
        raise ServiceError("Bitim topilmadi", "not_found", 404)
    if x.status != S.AWAITING:
        return x
    if _owns(x.buyer, x.gift_name) is None:
        raise ServiceError("NFT xaridor profilida hali ko'rinmayapti", "not_transferred", 409)
    return complete(public_id, "xaridor profilida ko'rindi")


def refund(admin, public_id) -> Listing:
    with transaction.atomic():
        x = _locked(public_id)
        if x.status == S.REFUNDED:
            return x
        if x.status != S.AWAITING:
            raise InvalidState("Faqat o'tkazish kutilayotgan bitim qaytariladi")
        wallet.credit(x.buyer, x.buyer_total, Tx.Type.REFUND, key=f"market:{x.public_id}:refund",
                      reference=str(x.public_id), description=f"NFT refund {x.gift_name}")
        x.status, x.closed_at = S.REFUNDED, timezone.now()
        x.save()
        store.audit(admin, "market.refund", x, refunded=x.buyer_total)
        notify_user(x.buyer, "nft_refund", msg.buyer_refunded(x))
        notify_user(x.seller, "nft_refund", msg.seller_refunded(x))
        return x


# ------------------------------------------------------------------ withdrawals
def withdrawable(user) -> int:
    w = Wallet.objects.filter(user=user).first()
    if w is None:
        return 0
    # sales add, withdrawals (negative) subtract, a rejected withdrawal (positive) gives back
    earned = w.transactions.filter(tx_type__in=[Tx.Type.SALE, Tx.Type.WITHDRAWAL]).aggregate(s=Sum("amount"))["s"] or 0
    return max(0, min(w.balance, earned))


def request_withdrawal(user, amount, card_number, key) -> Withdrawal:
    if not (isinstance(key, str) and 8 <= len(key) <= 64):
        raise ServiceError("idempotency_key (8-64 chars) required", "idempotency_key_required")
    card = re.sub(r"\s", "", str(card_number or ""))
    if not re.fullmatch(r"[0-9]{16}", card):
        raise ServiceError("Karta raqami 16 ta raqam bo'lishi kerak", "invalid_card")
    if type(amount) is not int or amount <= 0:
        raise InvalidAmount("Summa musbat butun son bo'lishi kerak")
    minimum = store.get_int("min_withdrawal")
    if minimum and amount < minimum:
        raise InvalidAmount(f"Minimal summa {minimum}", "below_min_withdrawal")
    with transaction.atomic():
        Wallet.objects.get_or_create(user=user)
        Wallet.objects.select_for_update().get(user=user)  # one withdrawal at a time per user
        old = Withdrawal.objects.filter(user=user, idempotency_key=key).first()
        if old:
            return old
        if amount > withdrawable(user):
            raise ServiceError("Yechish mumkin bo'lgan summadan ko'p", "not_withdrawable", 409)
        w = Withdrawal.objects.create(user=user, amount=amount, card_number=card, idempotency_key=key)
        wallet.debit(user, amount, Tx.Type.WITHDRAWAL, key=f"withdraw:{w.public_id}:debit",
                     reference=str(w.public_id), description="Withdrawal")
        notify_admin("withdrawal", msg.admin_withdrawal(w))
        return w


def process_withdrawal(admin, public_id, paid: bool) -> Withdrawal:
    with transaction.atomic():
        w = Withdrawal.objects.select_for_update(of=("self",)).select_related("user").filter(public_id=public_id).first()
        if w is None:
            raise ServiceError("So'rov topilmadi", "not_found", 404)
        target = Withdrawal.Status.PAID if paid else Withdrawal.Status.REJECTED
        if w.status == target:
            return w
        if w.status != Withdrawal.Status.PENDING:
            raise InvalidState("So'rov allaqachon ko'rib chiqilgan")
        if not paid:
            wallet.credit(w.user, w.amount, Tx.Type.WITHDRAWAL, key=f"withdraw:{w.public_id}:back",
                          reference=str(w.public_id), description="Withdrawal rejected")
        w.status, w.processed_at = target, timezone.now()
        w.save()
        store.audit(admin, "withdrawal.paid" if paid else "withdrawal.reject", w, amount=w.amount)
        notify_user(w.user, "withdrawal_result", msg.withdrawal_paid(w) if paid else msg.withdrawal_rejected(w))
        return w
