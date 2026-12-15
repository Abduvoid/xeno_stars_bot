from django.conf import settings
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users.permissions import IsSuperAdmin
from apps.wallet.errors import ServiceError
from . import store


class SettingsView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        return Response({k: store.get_int(k) for k in store.DEFAULTS})

    def put(self, request):
        data = request.data
        if not isinstance(data, dict) or not data:
            raise ServiceError("Expected an object of settings", "invalid_settings")
        for key, value in data.items():
            if key not in store.DEFAULTS:
                raise ServiceError(f"Unknown setting: {key}", "unknown_setting")
            try:
                store.set_int(key, value)
            except ValueError as e:
                raise ServiceError(str(e), "invalid_settings")
        store.audit(request.user, "settings.update", **{k: v for k, v in data.items()})
        return Response({k: store.get_int(k) for k in store.DEFAULTS})


PUBLIC_KEYS = ["stars_unit_price", "stars_min_qty", "stars_max_qty", "premium_1m_price", "premium_3m_price", "premium_6m_price",
               "premium_12m_price", "min_deposit", "max_deposit"]


class PublicSettingsView(APIView):
    """Prices come from the database, never hardcoded. No secrets here."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []  # every app start reads this; users behind one mobile IP would lock each other out

    def get(self, request):
        data = {k: store.get_int(k) for k in PUBLIC_KEYS}
        data["admin_username"] = settings.ADMIN_USERNAME
        data["channel_url"] = settings.ORDER_CHANNEL_URL
        from apps.payments.services import auto_mode
        data["auto_deposit"] = auto_mode()
        return Response(data)
