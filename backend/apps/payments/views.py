import hmac

from django.conf import settings
from django.http import FileResponse, Http404
from rest_framework import serializers
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users.permissions import IsStaffUser
from apps.wallet.errors import ServiceError
from . import services
from .models import BankSms, Deposit


class DepositSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")
    card_name = serializers.CharField(source="card.name")
    card_last4 = serializers.SerializerMethodField()
    auto_confirm = serializers.SerializerMethodField()
    number = serializers.IntegerField(source="pk", read_only=True)
    expires_at = serializers.SerializerMethodField()
    card_number = serializers.CharField(source="card.card_number", read_only=True)
    holder_name = serializers.CharField(source="card.holder_name", read_only=True)
    bank_name = serializers.CharField(source="card.bank_name", read_only=True)

    class Meta:
        model = Deposit
        fields = ["id", "number", "amount", "requested_amount", "status", "card_name", "card_last4", "card_number",
                  "holder_name", "bank_name", "reject_reason", "created_at", "expires_at", "auto_confirm"]

    def get_expires_at(self, d):
        return services.expires_at(d)

    def get_auto_confirm(self, d):
        """True while this deposit can still be credited by the bank SMS (exact amount, no receipt needed)."""
        return d.status in (Deposit.Status.PENDING, Deposit.Status.UNDER_REVIEW) and services.auto_mode()

    def get_card_last4(self, d):
        return d.card.card_number[-4:]


class AdminDepositSerializer(DepositSerializer):
    user_id = serializers.IntegerField(source="user.pk")
    telegram_id = serializers.IntegerField(source="user.telegram_id")
    tg_username = serializers.CharField(source="user.tg_username")
    has_receipt = serializers.SerializerMethodField()

    class Meta(DepositSerializer.Meta):
        fields = DepositSerializer.Meta.fields + ["user_id", "telegram_id", "tg_username", "has_receipt", "reviewed_at"]

    def get_has_receipt(self, d):
        return bool(d.receipt)


class TopUpSerializer(serializers.Serializer):
    card_id = serializers.IntegerField()
    amount = serializers.IntegerField(min_value=1)


class TopUpView(APIView):
    def post(self, request):
        s = TopUpSerializer(data=request.data); s.is_valid(raise_exception=True)
        d = services.create_deposit(request.user, s.validated_data["card_id"], s.validated_data["amount"])
        return Response(DepositSerializer(d).data, status=201)


class MyDepositsView(APIView):
    def get(self, request):
        qs = Deposit.objects.filter(user=request.user).select_related("card")[:100]
        return Response(DepositSerializer(qs, many=True).data)


class ReceiptView(APIView):
    parser_classes = [MultiPartParser]

    def post(self, request, pk):
        f = request.FILES.get("receipt")
        if f is None:
            raise ServiceError("receipt file required", "bad_receipt")
        secret = settings.BOT_API_SECRET
        via_bot = bool(secret) and hmac.compare_digest(request.headers.get("X-Bot-Secret", "").encode(), secret.encode())
        return Response(DepositSerializer(services.submit_receipt(request.user, pk, f, alert_admin=not via_bot)).data)


class DepositDetailView(APIView):
    def get(self, request, pk):
        return Response(DepositSerializer(services.get_own(request.user, pk)).data)


class PaidView(APIView):
    """User says they paid (manual mode): the deposit goes to the admin. Never credits anything."""
    def post(self, request, pk):
        secret = settings.BOT_API_SECRET
        via_bot = bool(secret) and hmac.compare_digest(request.headers.get("X-Bot-Secret", "").encode(), secret.encode())
        return Response(DepositSerializer(services.claim_paid(request.user, pk, alert_admin=not via_bot)).data)


class CancelView(APIView):
    def post(self, request, pk):
        return Response(DepositSerializer(services.cancel_deposit(request.user, pk)).data)


class AdminDepositListView(APIView):
    permission_classes = [IsStaffUser]

    def get(self, request):
        from django.db.models import Q
        from apps.dashboard.admin_api import paginate
        qs = Deposit.objects.select_related("card", "user")
        if st := request.query_params.get("status"):
            qs = qs.filter(status=st)
        if uid := request.query_params.get("user"):
            qs = qs.filter(user_id=uid) if uid.isdigit() else qs.none()
        if q := request.query_params.get("q", "").strip().lstrip("@"):
            cond = Q(user__tg_username__icontains=q)
            if q.isdigit():
                cond |= Q(user__telegram_id=int(q))
            qs = qs.filter(cond)
        return paginate(self, request, qs, AdminDepositSerializer)


class AdminApproveView(APIView):
    permission_classes = [IsStaffUser]

    def post(self, request, pk):
        d, created = services.approve_deposit(request.user, pk)
        return Response({**AdminDepositSerializer(d).data, "credited_now": created})


class AdminRejectView(APIView):
    permission_classes = [IsStaffUser]

    def post(self, request, pk):
        d = services.reject_deposit(request.user, pk, str(request.data.get("reason", "")))
        return Response(AdminDepositSerializer(d).data)


class AdminReceiptView(APIView):
    permission_classes = [IsStaffUser]

    def get(self, request, pk):
        d = Deposit.objects.filter(public_id=pk).first()
        if not d or not d.receipt:
            raise Http404
        return FileResponse(d.receipt.open("rb"))


def _first(data, *keys):
    for k in keys:
        v = data.get(k)
        if v not in (None, ""):
            return str(v)
    return ""


class SmsWebhookView(APIView):
    """Receives bank SMS from the card owner's phone (e.g. the open-source "SMS to URL Forwarder" app).
    The secret is in the URL because many forwarder apps cannot set headers. Always answers 200 to a valid
    secret so the phone does not retry forever; the outcome is in the body and in the admin SMS log."""
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    def post(self, request, token):
        secret = settings.SMS_WEBHOOK_SECRET
        if not secret or not hmac.compare_digest(token.encode(), secret.encode()):
            return Response({"detail": "forbidden"}, status=403)
        data = request.data if hasattr(request.data, "get") else {}
        text = _first(data, "text", "message", "body", "msg")
        if not text:
            return Response({"detail": "text required"}, status=400)
        row = services.ingest_sms(_first(data, "from", "sender", "phone", "address"), text,
                                  _first(data, "receivedStamp", "sentStamp", "timestamp", "time"))
        return Response({"status": row.status if row else "duplicate"})


class AdminSmsSerializer(serializers.ModelSerializer):
    deposit_id = serializers.UUIDField(source="deposit.public_id", allow_null=True, default=None)

    class Meta:
        model = BankSms
        fields = ["id", "sender", "text", "amount", "card_last4", "direction", "status", "note", "deposit_id",
                  "received_at"]


class AdminSmsListView(APIView):
    permission_classes = [IsStaffUser]

    def get(self, request):
        from apps.dashboard.admin_api import paginate
        qs = BankSms.objects.select_related("deposit")
        if st := request.query_params.get("status"):
            qs = qs.filter(status=st)
        return paginate(self, request, qs, AdminSmsSerializer)
