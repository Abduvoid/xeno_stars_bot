import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from .errors import ImmutableLedgerError


class Wallet(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="wallet")
    balance = models.BigIntegerField(default=0)  # integer UZS
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(balance__gte=0), name="wallet_balance_non_negative")]


class ImmutableQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ImmutableLedgerError("ledger rows are immutable")

    def delete(self):
        raise ImmutableLedgerError("ledger rows are immutable")

    def bulk_update(self, *a, **k):
        raise ImmutableLedgerError("ledger rows are immutable")


class WalletTransaction(models.Model):
    class Type(models.TextChoices):
        DEPOSIT = "deposit"
        PURCHASE = "purchase"
        REFUND = "refund"
        ADJUSTMENT = "adjustment"
        SALE = "sale"              # NFT marketplace earnings
        WITHDRAWAL = "withdrawal"  # earnings paid to a card (positive = a rejected request given back)

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name="transactions")
    tx_type = models.CharField(max_length=16, choices=Type.choices)
    amount = models.BigIntegerField()  # signed: + credit, - debit
    balance_after = models.BigIntegerField()
    idempotency_key = models.CharField(max_length=128, unique=True)
    reference = models.CharField(max_length=64, blank=True)
    description = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ImmutableQuerySet.as_manager()

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["wallet", "-id"])]
        constraints = [
            models.CheckConstraint(condition=~Q(amount=0), name="wallettx_amount_nonzero"),
            models.CheckConstraint(condition=Q(balance_after__gte=0), name="wallettx_balance_after_nonneg"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ImmutableLedgerError("ledger rows are immutable")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableLedgerError("ledger rows are immutable")
