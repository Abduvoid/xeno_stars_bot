from django.contrib import admin
from .models import BankCard


@admin.register(BankCard)
class BankCardAdmin(admin.ModelAdmin):
    list_display = ("name", "bank_name", "masked", "is_active", "is_default", "priority")
