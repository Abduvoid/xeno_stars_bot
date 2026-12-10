from django.urls import path
from . import views as v

urlpatterns = [path("api/premium/", v.PlansView.as_view())]
