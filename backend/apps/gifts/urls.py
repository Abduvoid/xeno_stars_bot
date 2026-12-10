from django.urls import include, path
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register("admin/gifts", views.AdminGiftViewSet, basename="admin-gifts")
urlpatterns = [path("api/gifts/", views.GiftListView.as_view()), path("api/", include(router.urls))]
