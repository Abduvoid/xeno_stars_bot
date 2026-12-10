from django.urls import path
from . import views

urlpatterns = [path("api/suppliers/<slug:slug>/callback/", views.supplier_callback)]
