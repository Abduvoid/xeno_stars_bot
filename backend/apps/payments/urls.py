from django.urls import path
from . import views as v

urlpatterns = [
    path("api/wallet/topup/", v.TopUpView.as_view()),
    path("api/wallet/deposits/", v.MyDepositsView.as_view()),
    path("api/wallet/deposits/<uuid:pk>/receipt/", v.ReceiptView.as_view()),
    path("api/wallet/deposits/<uuid:pk>/", v.DepositDetailView.as_view()),
    path("api/wallet/deposits/<uuid:pk>/paid/", v.PaidView.as_view()),
    path("api/wallet/deposits/<uuid:pk>/cancel/", v.CancelView.as_view()),
    path("api/admin/deposits/", v.AdminDepositListView.as_view()),
    path("api/admin/deposits/<uuid:pk>/approve/", v.AdminApproveView.as_view()),
    path("api/admin/deposits/<uuid:pk>/reject/", v.AdminRejectView.as_view()),
    path("api/admin/deposits/<uuid:pk>/receipt/", v.AdminReceiptView.as_view()),
    path("api/payments/sms/<str:token>/", v.SmsWebhookView.as_view()),
    path("api/admin/sms/", v.AdminSmsListView.as_view()),
]
