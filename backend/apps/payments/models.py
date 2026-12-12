import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class Deposit(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"
        UNDER_REVIEW = "under_review"
        APPROVED = "approved"
        REJECTED = "rejected"
        CANCELLED = "cancelled"
        EXPIRED = "expired"  # not paid within DEPOSIT_TTL_MINUTES; a late bank SMS can still credit it

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="deposits")
    card = models.ForeignKey("cards.BankCard", on_delete=models.PROTECT, related_name="deposits")
    amount = models.BigIntegerField()  # integer UZS: exactly what the user must transfer and what gets credited
    requested_amount = models.BigIntegerField(null=True, blank=True)  # what the user typed (auto mode adds a tail)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    receipt = models.FileField(upload_to="receipts/%Y/%m/", blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reject_reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["user", "status"]), models.Index(fields=["status", "-id"])]
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="deposit_amount_positive")]


class BankSms(models.Model):
    """An SMS forwarded from the card owner's phone. Kept forever: it is the evidence for every auto-credit."""
    class Status(models.TextChoices):
        MATCHED = "matched"      # credited a deposit automatically
        REVIEW = "review"        # looked like income but could not be matched safely: admin decides
        IGNORED = "ignored"      # not an incoming transfer (purchase, OTP, unknown sender...)
        DUPLICATE = "duplicate"  # same SMS delivered twice by the forwarder

    sender = models.CharField(max_length=64)
    text = models.TextField()
    fingerprint = models.CharField(max_length=64, unique=True)
    txn_key = models.CharField(max_length=80, null=True, blank=True, unique=True)  # one bank operation, any source
    received_at = models.DateTimeField(auto_now_add=True)
    amount = models.BigIntegerField(null=True, blank=True)
    card_last4 = models.CharField(max_length=4, blank=True)
    direction = models.CharField(max_length=8, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices)
    note = models.CharField(max_length=255, blank=True)
    deposit = models.ForeignKey(Deposit, null=True, blank=True, on_delete=models.PROTECT, related_name="sms")

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["status", "-id"])]
