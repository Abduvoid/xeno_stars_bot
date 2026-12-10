from django.urls import include, path
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register("admin/cards", views.AdminCardViewSet, basename="admin-cards")

urlpatterns = [
    path("api/cards/", views.ActiveCardsView.as_view()),
    path("api/", include(router.urls)),
]
