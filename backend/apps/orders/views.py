from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users.permissions import IsStaffUser
from apps.wallet.errors import ServiceError
from . import costs, services
from .models import Order


class OrderSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")
    gift_name = serializers.CharField(source="gift.name", default=None)

    class Meta:
        model = Order
        fields = ["id", "kind", "recipient_username", "recipient_verified", "quantity", "months", "gift_name", "unit_price",
                  "total_price", "status", "failure_reason", "created_at", "completed_at"]


class AdminOrderSerializer(OrderSerializer):
    user_id = serializers.IntegerField(source="user.pk")
    telegram_id = serializers.IntegerField(source="user.telegram_id")
    tg_username = serializers.CharField(source="user.tg_username")
    supplier_name = serializers.CharField(source="supplier.name", default=None)
    attempts = serializers.SerializerMethodField()
    last_error = serializers.SerializerMethodField()
    has_proof = serializers.SerializerMethodField()

    class Meta(OrderSerializer.Meta):
        fields = OrderSerializer.Meta.fields + ["user_id", "telegram_id", "tg_username", "supplier_name", "external_id",
                                                "attempts", "last_error", "has_proof", "review", "cost_price"]

    def get_has_proof(self, o):
        return bool(o.proof)

    def _txs(self, o):
        return list(o.supplier_txs.all())  # prefetched by the admin list

    def get_attempts(self, o):
        return sum(t.attempts for t in self._txs(o))

    def get_last_error(self, o):
        errs = [t for t in self._txs(o) if t.last_error]
        return max(errs, key=lambda t: t.updated_at).last_error if errs else ""


class CreateOrderSerializer(serializers.Serializer):
    recipient_username = serializers.CharField(max_length=64)
    idempotency_key = serializers.CharField(max_length=64)
    confirm_unverified = serializers.BooleanField(default=False)
    quantity = serializers.IntegerField(required=False)
    gift_id = serializers.IntegerField(required=False)
    months = serializers.IntegerField(required=False)


class _CreateView(APIView):
    kind = ""

    def post(self, request):
        s = CreateOrderSerializer(data=request.data); s.is_valid(raise_exception=True)
        d = s.validated_data
        if self.kind == Order.Kind.STARS and "quantity" not in d:
            raise ServiceError("quantity required", "invalid_quantity")
        if self.kind == Order.Kind.GIFT and "gift_id" not in d:
            raise ServiceError("gift_id required", "gift_unavailable")
        if self.kind == Order.Kind.PREMIUM and "months" not in d:
            raise ServiceError("months required", "invalid_months")
        order, created = services.create_order(
            request.user, self.kind, d["recipient_username"], d["idempotency_key"],
            quantity=d.get("quantity"), gift_id=d.get("gift_id"), months=d.get("months"),
            confirm_unverified=d["confirm_unverified"])
        return Response(OrderSerializer(order).data, status=201 if created else 200)


class StarsOrderView(_CreateView):
    kind = Order.Kind.STARS


class GiftOrderView(_CreateView):
    kind = Order.Kind.GIFT


class PremiumOrderView(_CreateView):
    kind = Order.Kind.PREMIUM


class MyOrdersView(APIView):
    def get(self, request):
        return Response(OrderSerializer(Order.objects.filter(user=request.user).select_related("gift")[:100], many=True).data)


class OrderDetailView(APIView):
    def get(self, request, pk):
        o = Order.objects.filter(public_id=pk, user=request.user).select_related("gift").first()
        if o is None:
            raise ServiceError("Order not found", "not_found", 404)
        return Response(OrderSerializer(o).data)


class AdminOrderListView(APIView):
    permission_classes = [IsStaffUser]

    def get(self, request):
        from django.db.models import Q
        from apps.dashboard.admin_api import paginate
        qs = Order.objects.select_related("gift", "user", "supplier").prefetch_related("supplier_txs")
        if st := request.query_params.get("status"):
            qs = qs.filter(status=st)
        if kind := request.query_params.get("kind"):
            qs = qs.filter(kind=kind)
        if uid := request.query_params.get("user"):
            qs = qs.filter(user_id=uid) if uid.isdigit() else qs.none()
        if q := request.query_params.get("q", "").strip().lstrip("@"):
            cond = Q(recipient_username__icontains=q) | Q(user__tg_username__icontains=q)
            if q.isdigit():
                cond |= Q(user__telegram_id=int(q))
            try:
                import uuid
                cond |= Q(public_id=uuid.UUID(q))
            except ValueError:
                pass
            qs = qs.filter(cond)
        return paginate(self, request, qs, AdminOrderSerializer)


def _order_pk(public_id):
    pk = Order.objects.filter(public_id=public_id).values_list("pk", flat=True).first()
    if pk is None:
        raise ServiceError("Order not found", "not_found", 404)
    return pk


class AdminCompleteView(APIView):
    permission_classes = [IsStaffUser]

    def post(self, request, pk):
        cost = str(request.data.get("cost") or "").strip()  # optional; form data arrives as text
        o = services.complete_manual(request.user, _order_pk(pk), str(request.data.get("reference", "")),
                                     photo=request.FILES.get("photo"), review=str(request.data.get("review", "")),
                                     cost=costs.check_cost(int(cost) if cost.isascii() and cost.isdigit() else None) if cost else None)
        return Response(AdminOrderSerializer(o).data)


class AdminCostView(APIView):
    permission_classes = [IsStaffUser]

    def post(self, request, pk):
        return Response(AdminOrderSerializer(costs.set_cost(request.user, _order_pk(pk), request.data.get("cost"))).data)


class AdminProofView(APIView):
    permission_classes = [IsStaffUser]

    def post(self, request, pk):
        o = services.publish_proof(request.user, _order_pk(pk), photo=request.FILES.get("photo"),
                                   review=str(request.data.get("review", "")))
        return Response(AdminOrderSerializer(o).data)


class AdminFailView(APIView):
    permission_classes = [IsStaffUser]

    def post(self, request, pk):
        reason = str(request.data.get("reason", "")).strip() or "Admin tomonidan bekor qilindi"
        return Response(AdminOrderSerializer(services.fail_order(request.user, _order_pk(pk), reason)).data)


class AdminRequeueView(APIView):
    permission_classes = [IsStaffUser]

    def post(self, request, pk):
        return Response(AdminOrderSerializer(services.requeue(request.user, _order_pk(pk))).data)
