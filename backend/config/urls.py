from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/health/", health),
    path("", include("apps.users.urls")),
    path("", include("apps.wallet.urls")),
    path("", include("apps.cards.urls")),
    path("", include("apps.payments.urls")),
    path("", include("apps.dashboard.urls")),
    path("", include("apps.orders.urls")),
    path("", include("apps.stars.urls")),
    path("", include("apps.gifts.urls")),
    path("", include("apps.premium.urls")),
    path("", include("apps.suppliers.urls")),
    path("", include("apps.leaderboard.urls")),
    path("", include("apps.market.urls")),
]
