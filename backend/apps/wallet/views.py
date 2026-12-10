from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.payments.models import Deposit
from .models import Wallet, WalletTransaction


class TxSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")

    class Meta:
        model = WalletTransaction
        fields = ["id", "tx_type", "amount", "balance_after", "reference", "description", "created_at"]


class WalletView(APIView):
    def get(self, request):
        wallet, _ = Wallet.objects.get_or_create(user=request.user)
        pending = Deposit.objects.filter(
            user=request.user, status__in=[Deposit.Status.PENDING, Deposit.Status.UNDER_REVIEW]).count()
        return Response({"balance": wallet.balance, "currency": "UZS", "pending_deposits": pending})


class TransactionsView(APIView):
    def get(self, request):
        qs = WalletTransaction.objects.filter(wallet__user=request.user)
        if t := request.query_params.get("type"):
            qs = qs.filter(tx_type=t)
        return Response(TxSerializer(qs[:100], many=True).data)
