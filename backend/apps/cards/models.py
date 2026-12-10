from django.db import models, transaction
from django.db.models import Q


class BankCard(models.Model):
    name = models.CharField(max_length=80)
    bank_name = models.CharField(max_length=80)
    card_number = models.CharField(max_length=16)
    holder_name = models.CharField(max_length=120)
    instructions = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)
    priority = models.PositiveIntegerField(default=100)  # lower = shown first
    min_payment = models.BigIntegerField(null=True, blank=True)
    max_payment = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_default", "priority", "id"]
        constraints = [
            models.UniqueConstraint(fields=["is_default"], condition=Q(is_default=True), name="one_default_card"),
        ]

    @property
    def masked(self):
        return f"**** **** **** {self.card_number[-4:]}"

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.is_default:
                BankCard.objects.exclude(pk=self.pk).filter(is_default=True).update(is_default=False)
            super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} {self.masked}"  # never the full number
