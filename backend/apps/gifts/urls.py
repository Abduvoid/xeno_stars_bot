from django.urls import include, path
from rest_framework.routers import DefaultRouter
from . import catalog, views

router = DefaultRouter()
router.register("admin/gifts", views.AdminGiftViewSet, basename="admin-gifts")
urlpatterns = [path("api/gifts/", views.GiftListView.as_view()),
               path("api/public/gift/<int:pk>/image/", catalog.GiftImageView.as_view()),
               path("api/admin/gifts/sync/", views.GiftSyncView.as_view()),
               path("api/", include(router.urls))]
