from django.contrib import admin
from .models import Wallet, WalletTransaction


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, r): return False
    def has_change_permission(self, r, o=None): return False
    def has_delete_permission(self, r, o=None): return False


admin.site.register(Wallet, ReadOnly)
admin.site.register(WalletTransaction, ReadOnly)
