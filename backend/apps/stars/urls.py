from django.urls import include, path
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register("admin/stars-packages", views.AdminPackageViewSet, basename="admin-stars-packages")
urlpatterns = [path("api/stars/packages/", views.PackagesView.as_view()), path("api/", include(router.urls))]
