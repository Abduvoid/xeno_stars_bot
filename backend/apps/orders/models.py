import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class Order(models.Model):
    class Kind(models.TextChoices):
        STARS = "stars"
        GIFT = "gift"
        PREMIUM = "premium"

    class Status(models.TextChoices):
        PROCESSING = "processing"
        MANUAL_PROCESSING = "manual_processing"
        COMPLETED = "completed"  # ONLY after verified supplier delivery or explicit admin confirmation
        FAILED = "failed"        # funds refunded

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    kind = models.CharField(max_length=8, choices=Kind.choices)
    recipient_username = models.CharField(max_length=32)
    recipient_verified = models.BooleanField(default=False)
    quantity = models.PositiveIntegerField(null=True, blank=True)
    months = models.PositiveSmallIntegerField(null=True, blank=True)  # premium duration
    gift = models.ForeignKey("gifts.Gift", null=True, blank=True, on_delete=models.PROTECT)
    unit_price = models.BigIntegerField()
    total_price = models.BigIntegerField()
    cost_price = models.BigIntegerField(null=True, blank=True)  # what it cost us in so'm; NULL = not known (orders.costs)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PROCESSING)
    supplier = models.ForeignKey("suppliers.Supplier", null=True, blank=True, on_delete=models.SET_NULL)
    external_id = models.CharField(max_length=128, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    proof = models.FileField(upload_to="proofs/%Y/%m/", blank=True)  # admin's delivery screenshot, posted to the channel
    review = models.CharField(max_length=500, blank=True)            # the customer's own words, posted to the channel
    idempotency_key = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["user", "-id"]), models.Index(fields=["status", "-id"])]
        constraints = [
            models.UniqueConstraint(fields=["user", "idempotency_key"], name="order_idem_per_user"),
            models.CheckConstraint(condition=Q(total_price__gt=0), name="order_total_positive"),
            models.CheckConstraint(
                condition=(Q(kind="stars", quantity__isnull=False, gift__isnull=True, months__isnull=True)
                           | Q(kind="gift", gift__isnull=False, quantity__isnull=True, months__isnull=True)
                           | Q(kind="premium", months__in=[1, 3, 6, 12], quantity__isnull=True, gift__isnull=True)),
                name="order_kind_fields"),
        ]
