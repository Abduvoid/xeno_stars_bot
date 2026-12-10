from django.db import transaction

from .errors import IdempotencyConflict, InsufficientFunds, InvalidAmount
from .models import Wallet, WalletTransaction

T = WalletTransaction.Type


def _check_amount(amount):
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        raise InvalidAmount("Amount must be a positive integer (UZS)")


def _apply(user, delta, tx_type, key, reference="", description=""):
    if not key:
        raise InvalidAmount("idempotency key required", "idempotency_key_required")
    with transaction.atomic():
        wallet, _ = Wallet.objects.get_or_create(user=user)
        wallet = Wallet.objects.select_for_update().get(pk=wallet.pk)  # serialises concurrent ops
        existing = WalletTransaction.objects.filter(idempotency_key=key).first()  # re-check under lock
        if existing:
            if (existing.wallet_id, existing.amount, existing.tx_type) != (wallet.pk, delta, tx_type):
                raise IdempotencyConflict("Idempotency key reused with different parameters")
            return existing, False
        new_balance = wallet.balance + delta
        if new_balance < 0:
            raise InsufficientFunds("Insufficient balance")
        wallet.balance = new_balance
        wallet.save(update_fields=["balance", "updated_at"])
        tx = WalletTransaction.objects.create(
            wallet=wallet, tx_type=tx_type, amount=delta, balance_after=new_balance,
            idempotency_key=key, reference=reference, description=description[:255],
        )
        return tx, True


def credit(user, amount, tx_type, key, reference="", description=""):
    _check_amount(amount)
    return _apply(user, amount, tx_type, key, reference, description)


def debit(user, amount, tx_type, key, reference="", description=""):
    _check_amount(amount)
    return _apply(user, -amount, tx_type, key, reference, description)
