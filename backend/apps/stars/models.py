from django.db import models


class StarsPackage(models.Model):
    quantity = models.PositiveIntegerField(unique=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=100)

    class Meta:
        ordering = ["sort_order", "quantity"]
