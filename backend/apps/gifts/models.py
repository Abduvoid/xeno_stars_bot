from django.db import models


class Gift(models.Model):
    name = models.CharField(max_length=80)
    description = models.TextField(blank=True)
    image_url = models.URLField(blank=True)
    category = models.CharField(max_length=40, blank=True)
    price = models.BigIntegerField()  # integer UZS
    is_available = models.BooleanField(default=True)
    supplier = models.ForeignKey("suppliers.Supplier", null=True, blank=True, on_delete=models.SET_NULL)
    supplier_ref = models.CharField(max_length=64, blank=True)
    sort_order = models.PositiveIntegerField(default=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [models.CheckConstraint(condition=models.Q(price__gt=0), name="gift_price_positive")]

    def __str__(self):
        return self.name
