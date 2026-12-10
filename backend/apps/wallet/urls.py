from django.urls import path
from . import views

urlpatterns = [
    path("api/wallet/", views.WalletView.as_view()),
    path("api/wallet/transactions/", views.TransactionsView.as_view()),
]
