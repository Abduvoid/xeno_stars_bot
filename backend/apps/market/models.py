import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class NftImage(models.Model):
    """Telegram file_id of an NFT's picture, remembered so it can be served without exposing the bot token."""
    name = models.CharField(max_length=80, unique=True)
    file_id = models.CharField(max_length=255)


class Listing(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active"
        AWAITING = "awaiting_transfer"  # buyer's money is held until the NFT arrives
        COMPLETED = "completed"
        CANCELLED = "cancelled"
        REFUNDED = "refunded"

    class FeePayer(models.TextChoices):
        SELLER = "seller"
        BUYER = "buyer"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="nft_listings")
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="nft_purchases")
    gift_name = models.CharField(max_length=80)  # unique NFT slug: t.me/nft/<gift_name>
    title = models.CharField(max_length=80)
    number = models.PositiveIntegerField()
    model_name = models.CharField(max_length=80, blank=True)
    center_color = models.PositiveIntegerField(default=0)
    edge_color = models.PositiveIntegerField(default=0)
    price = models.BigIntegerField()
    fee_payer = models.CharField(max_length=8, choices=FeePayer.choices)
    fee_percent = models.PositiveSmallIntegerField()
    fee = models.BigIntegerField()
    # Telegram charges Stars to move an NFT; the seller pays Telegram. If the buyer covers it, its price in
    # so'm is added to what the buyer pays and passed on to the seller.
    transfer_payer = models.CharField(max_length=8, choices=FeePayer.choices, default=FeePayer.SELLER)
    transfer_stars = models.PositiveIntegerField(default=0)
    transfer_cost = models.BigIntegerField(default=0)
    buyer_total = models.BigIntegerField()
    seller_amount = models.BigIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    sold_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["status", "-id"])]
        constraints = [
            models.UniqueConstraint(fields=["gift_name"], condition=Q(status__in=["active", "awaiting_transfer"]),
                                    name="listing_one_open_per_nft"),
            models.CheckConstraint(condition=Q(price__gt=0, seller_amount__gt=0, buyer_total__gt=0), name="listing_amounts_positive"),
        ]


class Withdrawal(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"
        PAID = "paid"
        REJECTED = "rejected"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="withdrawals")
    amount = models.BigIntegerField()
    card_number = models.CharField(max_length=19)
    idempotency_key = models.CharField(max_length=64)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]
        constraints = [models.UniqueConstraint(fields=["user", "idempotency_key"], name="withdrawal_idem")]
