from django.urls import path
from . import views as v

urlpatterns = [
    path("api/stars/orders/", v.StarsOrderView.as_view()),
    path("api/gifts/orders/", v.GiftOrderView.as_view()),
    path("api/premium/orders/", v.PremiumOrderView.as_view()),
    path("api/orders/", v.MyOrdersView.as_view()),
    path("api/orders/<uuid:pk>/", v.OrderDetailView.as_view()),
    path("api/admin/orders/", v.AdminOrderListView.as_view()),
    path("api/admin/orders/<uuid:pk>/complete/", v.AdminCompleteView.as_view()),
    path("api/admin/orders/<uuid:pk>/proof/", v.AdminProofView.as_view()),
    path("api/admin/orders/<uuid:pk>/cost/", v.AdminCostView.as_view()),
    path("api/admin/orders/<uuid:pk>/fail/", v.AdminFailView.as_view()),
    path("api/admin/orders/<uuid:pk>/requeue/", v.AdminRequeueView.as_view()),
]
