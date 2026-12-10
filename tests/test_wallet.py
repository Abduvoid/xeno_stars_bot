import pytest
from apps.wallet import services as w
from apps.wallet.errors import IdempotencyConflict, ImmutableLedgerError, InsufficientFunds, InvalidAmount
from apps.wallet.models import Wallet, WalletTransaction
from django.db import IntegrityError, transaction

T = WalletTransaction.Type


def bal(u):
    return Wallet.objects.get(user=u).balance


def test_credit_debit_and_ledger_sum(user):
    w.credit(user, 1000, T.DEPOSIT, "k1")
    w.debit(user, 300, T.PURCHASE, "k2")
    assert bal(user) == 700
    txs = WalletTransaction.objects.filter(wallet__user=user)
    assert sum(t.amount for t in txs) == 700
    assert txs.first().balance_after == 700


def test_no_negative_balance(user):
    w.credit(user, 100, T.DEPOSIT, "k1")
    with pytest.raises(InsufficientFunds):
        w.debit(user, 101, T.PURCHASE, "k2")
    assert bal(user) == 100
    assert WalletTransaction.objects.count() == 1


def test_idempotent_replay_does_not_double_apply(user):
    _, c1 = w.credit(user, 500, T.DEPOSIT, "same")
    _, c2 = w.credit(user, 500, T.DEPOSIT, "same")
    assert (c1, c2) == (True, False) and bal(user) == 500


def test_idempotency_key_reuse_with_other_amount_conflicts(user):
    w.credit(user, 500, T.DEPOSIT, "same")
    with pytest.raises(IdempotencyConflict):
        w.credit(user, 600, T.DEPOSIT, "same")
    assert bal(user) == 500


@pytest.mark.parametrize("bad", [0, -5, 1.5, "100", True, None])
def test_rejects_non_integer_or_nonpositive(user, bad):
    with pytest.raises(InvalidAmount):
        w.credit(user, bad, T.DEPOSIT, "k")


def test_ledger_is_immutable(user):
    tx, _ = w.credit(user, 100, T.DEPOSIT, "k")
    tx.amount = 5
    with pytest.raises(ImmutableLedgerError):
        tx.save()
    with pytest.raises(ImmutableLedgerError):
        tx.delete()
    with pytest.raises(ImmutableLedgerError):
        WalletTransaction.objects.all().update(amount=1)
    with pytest.raises(ImmutableLedgerError):
        WalletTransaction.objects.all().delete()


def test_db_constraint_blocks_negative_balance(user):
    w.credit(user, 10, T.DEPOSIT, "k")
    with pytest.raises(IntegrityError), transaction.atomic():
        Wallet.objects.filter(user=user).update(balance=-1)


def test_refund_creates_record(user):
    w.credit(user, 1000, T.DEPOSIT, "d")
    w.debit(user, 400, T.PURCHASE, "p")
    w.credit(user, 400, T.REFUND, "r:p")
    assert bal(user) == 1000 and WalletTransaction.objects.filter(tx_type=T.REFUND).count() == 1
