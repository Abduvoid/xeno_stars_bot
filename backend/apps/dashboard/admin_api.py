"""Admin dashboard API: statistics, users, balance adjustments, suppliers and the audit log.

Rules: staff may read; only the superadmin changes roles, blocks users, adjusts balances or edits suppliers.
Every balance change goes through the wallet ledger (atomic, row-locked, idempotent). Nothing here can mark an
order delivered: order state changes stay in apps.orders.services.
"""
import logging
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, F, IntegerField, Min, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from rest_framework import serializers
from rest_framework.pagination import LimitOffsetPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.market.models import Listing
from apps.notifications import messages as msg, telegram
from apps.notifications.services import notify_user
from apps.orders.models import Order
from apps.payments.models import Deposit
from apps.suppliers import fragment_uz, registry
from apps.suppliers.models import Supplier, SupplierTransaction
from apps.users.models import ReferralReward, User
from apps.users.permissions import IsStaffUser, IsSuperAdmin
from apps.wallet import services as wallet
from apps.wallet.errors import ServiceError
from apps.wallet.models import Wallet, WalletTransaction
from . import store
from .models import AuditLog

log = logging.getLogger(__name__)
OS, DS = Order.Status, Deposit.Status
MAX_DAYS = 366


class AdminPagination(LimitOffsetPagination):
    default_limit = 50
    max_limit = 100


def paginate(view, request, qs, serializer_cls):
    p = AdminPagination()
    page = p.paginate_queryset(qs, request, view=view)
    return Response({"count": p.count, "results": serializer_cls(page, many=True).data})


def _sum(qs, field="amount"):
    return qs.aggregate(s=Coalesce(Sum(field), Value(0)))["s"]


# ---------------------------------------------------------------- statistics
class StatsView(APIView):
    """Real figures from the database. 'sales' is what customers paid for completed orders.
    Profit counts only orders whose cost is known (orders.costs); the others are listed under profit.missing."""
    permission_classes = [IsStaffUser]

    def get(self, request):
        tz = ZoneInfo(settings.TIME_ZONE)
        today = timezone.now().astimezone(tz).date()
        raw = request.query_params.get("days", "30")
        if raw == "all":
            first = User.objects.aggregate(d=Min("date_joined"))["d"]
            days = max(1, (today - first.astimezone(tz).date()).days + 1)
        else:
            try:
                days = int(raw)
            except ValueError:
                raise ServiceError("days must be an integer or 'all'", "bad_request")
            if not 1 <= days <= MAX_DAYS:
                raise ServiceError(f"days must be between 1 and {MAX_DAYS}", "bad_request")
        start_day = today - timedelta(days=days - 1)
        since = timezone.make_aware(timezone.datetime.combine(start_day, timezone.datetime.min.time()), tz)

        completed = Order.objects.filter(status=OS.COMPLETED, completed_at__gte=since)
        approved = Deposit.objects.filter(status=DS.APPROVED, reviewed_at__gte=since)
        orders_period = Order.objects.filter(created_at__gte=since)

        by_status = dict(Order.objects.values_list("status").annotate(n=Count("id")))
        priced, unpriced = completed.filter(cost_price__isnull=False), completed.filter(cost_price__isnull=True)
        gain = F("total_price") - F("cost_price")
        by_kind = {k: {"count": 0, "sales": 0, "profit": 0} for k in Order.Kind.values}
        for row in completed.values("kind").annotate(n=Count("id"), s=Sum("total_price")):
            by_kind[row["kind"]].update(count=row["n"], sales=row["s"])
        for row in priced.values("kind").annotate(p=Sum(gain)):
            by_kind[row["kind"]]["profit"] = row["p"]

        sales_known, cost = _sum(priced, "total_price"), _sum(priced, "cost_price")
        nft_fees = _sum(Listing.objects.filter(status=Listing.Status.COMPLETED, closed_at__gte=since), "fee")
        gifts_given = _sum(ReferralReward.objects.filter(status=ReferralReward.Status.SENT, sent_at__gte=since), "cost_price")
        net = sales_known - cost + nft_fees - gifts_given

        series = {start_day + timedelta(days=i): {"sales": 0, "profit": 0, "orders": 0, "deposits": 0} for i in range(days)}
        for row in priced.annotate(d=TruncDate("completed_at", tzinfo=tz)).values("d").annotate(p=Sum(gain)):
            series[row["d"]]["profit"] = row["p"]
        for row in completed.annotate(d=TruncDate("completed_at", tzinfo=tz)).values("d").annotate(s=Sum("total_price")):
            series[row["d"]]["sales"] = row["s"]
        for row in orders_period.annotate(d=TruncDate("created_at", tzinfo=tz)).values("d").annotate(n=Count("id")):
            series[row["d"]]["orders"] = row["n"]
        for row in approved.annotate(d=TruncDate("reviewed_at", tzinfo=tz)).values("d").annotate(s=Sum("amount")):
            series[row["d"]]["deposits"] = row["s"]

        return Response({
            "days": days, "since": since.isoformat(),
            "users": {"total": User.objects.count(), "new": User.objects.filter(date_joined__gte=since).count(),
                      "blocked": User.objects.filter(is_blocked=True).count(),
                      "buyers": completed.values("user").distinct().count()},
            "wallets": {"total_balance": _sum(Wallet.objects.all(), "balance"),
                        "adjusted": _sum(WalletTransaction.objects.filter(
                            tx_type=WalletTransaction.Type.ADJUSTMENT, created_at__gte=since))},
            "profit": {
                "net": net, "sales": sales_known, "cost": cost, "nft_fees": nft_fees, "referral_gifts": gifts_given,
                "missing": {"count": unpriced.count(), "sales": _sum(unpriced, "total_price"),
                            "orders": [{"id": o.public_id, "kind": o.kind, "quantity": o.quantity, "months": o.months,
                                        "gift_name": o.gift.name if o.gift_id else None, "total_price": o.total_price,
                                        "recipient_username": o.recipient_username}
                                       for o in unpriced.select_related("gift")[:10]]},
            },
            "deposits": {"approved_sum": _sum(approved), "approved_count": approved.count(),
                         "under_review": Deposit.objects.filter(status=DS.UNDER_REVIEW).count(),
                         "pending": Deposit.objects.filter(status=DS.PENDING).count()},
            "orders": {
                "by_status": {s: by_status.get(s, 0) for s in OS.values},
                "created": orders_period.count(),
                "completed": completed.count(),
                "sales": _sum(completed, "total_price"),
                "refunded": _sum(Order.objects.filter(status=OS.FAILED, updated_at__gte=since), "total_price"),
                "held": _sum(Order.objects.filter(status__in=[OS.PROCESSING, OS.MANUAL_PROCESSING]), "total_price"),
                "by_kind": by_kind,
            },
            "series": [{"date": d.isoformat(), **v} for d, v in sorted(series.items())],
        })


class FundsView(APIView):
    """What the shop can still deliver: TON for Stars/Premium and the bot's own Stars for gifts. None = unavailable.
    Read live from the suppliers, so it is separate from the statistics and remembered for a minute."""
    permission_classes = [IsStaffUser]

    def get(self, request):
        data = cache.get("admin:funds")
        if data is None:
            data = {"ton": None, "stars_left": None, "bot_stars": None}
            if settings.FRAGMENTAPI_UZ_KEY:
                try:
                    api = fragment_uz.FragmentUzSupplier()
                    ton = fragment_uz._dec(api._post("/wallet/balance", {}).get("balance_ton"))
                    data["ton"] = float(ton)
                    per_1000 = fragment_uz._dec(api._post("/stars/pricing", {"amount": 1000})["price"]["ton"])
                    data["stars_left"] = max(0, int((ton - fragment_uz.GAS_MARGIN) * 1000 / per_1000))
                except Exception as e:
                    log.warning("supplier balance unavailable: %s", type(e).__name__)
            try:
                data["bot_stars"] = telegram.call_api("getMyStarBalance", {})["amount"]
            except Exception as e:
                log.warning("bot Star balance unavailable: %s", type(e).__name__)
            cache.set("admin:funds", data, 60)
        return Response(data)


# ---------------------------------------------------------------- users
def _users_qs():
    spent = (Order.objects.filter(user=OuterRef("pk"), status=OS.COMPLETED).values("user")
             .annotate(s=Sum("total_price")).values("s"))
    n_orders = Order.objects.filter(user=OuterRef("pk")).values("user").annotate(n=Count("id")).values("n")
    balance = Wallet.objects.filter(user=OuterRef("pk")).values("balance")
    return User.objects.annotate(
        balance=Coalesce(Subquery(balance, output_field=IntegerField()), Value(0)),
        spent=Coalesce(Subquery(spent, output_field=IntegerField()), Value(0)),
        orders_count=Coalesce(Subquery(n_orders, output_field=IntegerField()), Value(0)),
    ).order_by("-id")


class AdminUserSerializer(serializers.ModelSerializer):
    balance = serializers.IntegerField(read_only=True)
    spent = serializers.IntegerField(read_only=True)
    orders_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "telegram_id", "tg_username", "first_name", "phone", "is_staff", "is_superuser", "is_blocked",
                  "date_joined", "balance", "spent", "orders_count"]


class AdminTxSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="public_id")

    class Meta:
        model = WalletTransaction
        fields = ["id", "tx_type", "amount", "balance_after", "reference", "description", "created_at"]


def _get_user(pk):
    u = _users_qs().filter(pk=pk).first()
    if u is None:
        raise ServiceError("User not found", "not_found", 404)
    return u


class UserListView(APIView):
    permission_classes = [IsStaffUser]

    def get(self, request):
        qs = _users_qs()
        if q := request.query_params.get("q", "").strip().lstrip("@"):
            cond = Q(tg_username__icontains=q) | Q(first_name__icontains=q) | Q(phone__icontains=q)
            if q.isdigit():
                cond |= Q(telegram_id=int(q))
            qs = qs.filter(cond)
        role = request.query_params.get("role")
        if role == "staff":
            qs = qs.filter(is_staff=True)
        elif role == "blocked":
            qs = qs.filter(is_blocked=True)
        return paginate(self, request, qs, AdminUserSerializer)


class BroadcastTargetsView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        ids = (User.objects.filter(is_blocked=False, is_active=True, telegram_id__isnull=False)
               .order_by("id").values_list("telegram_id", flat=True))
        return Response({"telegram_ids": list(ids)})


class UserDetailView(APIView):
    permission_classes = [IsStaffUser]

    def get(self, request, pk):
        from apps.orders.views import AdminOrderSerializer
        from apps.payments.views import AdminDepositSerializer
        u = _get_user(pk)
        return Response({
            **AdminUserSerializer(u).data,
            "transactions": AdminTxSerializer(WalletTransaction.objects.filter(wallet__user=u)[:30], many=True).data,
            "orders": AdminOrderSerializer(Order.objects.filter(user=u).select_related("gift", "user", "supplier")
                                           .prefetch_related("supplier_txs")[:20], many=True).data,
            "deposits": AdminDepositSerializer(Deposit.objects.filter(user=u).select_related("card", "user")[:20],
                                               many=True).data,
        })


def _guard_target(request, u):
    if u.pk == request.user.pk:
        raise ServiceError("You cannot change your own account", "forbidden_target", 403)
    if u.is_superuser:
        raise ServiceError("The superadmin account cannot be changed here", "forbidden_target", 403)


def _strict_bool(v, name):
    if not isinstance(v, bool):
        raise ServiceError(f"{name} must be true or false", "bad_request")
    return v


class UserBlockView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, pk):
        u = _get_user(pk)
        _guard_target(request, u)
        blocked = _strict_bool(request.data.get("blocked"), "blocked")
        reason = str(request.data.get("reason", ""))[:255]
        if u.is_blocked != blocked:
            User.objects.filter(pk=u.pk).update(is_blocked=blocked)
            store.audit(request.user, "user.block" if blocked else "user.unblock", u, reason=reason)
        return Response(AdminUserSerializer(_get_user(pk)).data)


class UserStaffView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, pk):
        u = _get_user(pk)
        _guard_target(request, u)
        is_staff = _strict_bool(request.data.get("is_staff"), "is_staff")
        if u.is_staff != is_staff:
            User.objects.filter(pk=u.pk).update(is_staff=is_staff)
            store.audit(request.user, "user.staff_grant" if is_staff else "user.staff_revoke", u)
        return Response(AdminUserSerializer(_get_user(pk)).data)


class AdjustSerializer(serializers.Serializer):
    amount = serializers.IntegerField()  # signed integer UZS: + credit, - debit
    reason = serializers.CharField(min_length=3, max_length=200)
    idempotency_key = serializers.CharField(min_length=8, max_length=64)

    def validate_amount(self, v):
        if isinstance(self.initial_data.get("amount"), bool) or not isinstance(self.initial_data.get("amount"), int):
            raise serializers.ValidationError("amount must be an integer number of UZS")
        if v == 0:
            raise serializers.ValidationError("amount cannot be zero")
        return v


class UserAdjustView(APIView):
    """Manual correction of a balance. Goes through the immutable ledger (type 'adjustment'); a replayed
    idempotency key is a no-op, a negative adjustment can never push the balance below zero."""
    permission_classes = [IsSuperAdmin]

    def post(self, request, pk):
        u = _get_user(pk)
        s = AdjustSerializer(data=request.data); s.is_valid(raise_exception=True)
        amount, reason, key = s.validated_data["amount"], s.validated_data["reason"], s.validated_data["idempotency_key"]
        op = wallet.credit if amount > 0 else wallet.debit
        tx, created = op(u, abs(amount), WalletTransaction.Type.ADJUSTMENT, key=f"adjust:{key}",
                         reference=f"admin:{request.user.pk}", description=f"Admin: {reason}")
        if created:
            store.audit(request.user, "wallet.adjust", u, amount=amount, reason=reason)
            notify_user(u, "balance_adjusted", msg.balance_adjusted(amount, reason))
        return Response({"created": created, "transaction": AdminTxSerializer(tx).data,
                         "user": AdminUserSerializer(_get_user(pk)).data}, status=201 if created else 200)


# ---------------------------------------------------------------- suppliers
def available_kinds():
    return ["manual", *sorted(registry.ADAPTERS)]


class SupplierSerializer(serializers.ModelSerializer):
    adapter_available = serializers.SerializerMethodField()
    tx_counts = serializers.SerializerMethodField()

    class Meta:
        model = Supplier
        fields = ["id", "name", "slug", "kind", "is_active", "priority", "created_at", "adapter_available", "tx_counts"]
        read_only_fields = ["created_at"]

    def validate_kind(self, v):
        # No fake integrations: only 'manual' or a kind with a real adapter registered in code.
        if v not in available_kinds():
            raise serializers.ValidationError(
                f"No adapter for '{v}'. Available: {', '.join(available_kinds())}")
        return v

    def get_adapter_available(self, s):
        return s.kind == "manual" or s.kind in registry.ADAPTERS

    def get_tx_counts(self, s):
        counts = dict(SupplierTransaction.objects.filter(supplier=s).values_list("status").annotate(n=Count("id")))
        return {k: counts.get(k, 0) for k in SupplierTransaction.Status.values}


class SupplierListView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        return Response({"kinds": available_kinds(),
                         "results": SupplierSerializer(Supplier.objects.all(), many=True).data})

    def post(self, request):
        s = SupplierSerializer(data=request.data); s.is_valid(raise_exception=True)
        row = s.save()
        store.audit(request.user, "supplier.create", row, kind=row.kind)
        return Response(SupplierSerializer(row).data, status=201)


def _get_supplier(pk):
    row = Supplier.objects.filter(pk=pk).first()
    if row is None:
        raise ServiceError("Supplier not found", "not_found", 404)
    return row


class SupplierDetailView(APIView):
    """No DELETE: supplier rows are referenced by orders and transactions. Disable instead."""
    permission_classes = [IsSuperAdmin]

    def patch(self, request, pk):
        row = _get_supplier(pk)
        s = SupplierSerializer(row, data=request.data, partial=True); s.is_valid(raise_exception=True)
        row = s.save()
        store.audit(request.user, "supplier.update", row, **{k: request.data[k] for k in request.data
                                                             if k in ("name", "kind", "is_active", "priority")})
        return Response(SupplierSerializer(row).data)


class SupplierBalanceView(APIView):
    """Asks the supplier's own API. Kept off the list endpoint because it is a network call."""
    permission_classes = [IsSuperAdmin]

    def get(self, request, pk):
        row = _get_supplier(pk)
        if row.kind == "manual" or row.kind not in registry.ADAPTERS:
            return Response({"supported": False, "balance": None, "error": ""})
        try:
            bal = registry.ADAPTERS[row.kind]().get_balance()
        except Exception as e:  # report, never crash the dashboard
            return Response({"supported": True, "balance": None, "error": type(e).__name__})
        return Response({"supported": bal is not None, "balance": bal, "error": ""})


# ---------------------------------------------------------------- audit log
class AuditSerializer(serializers.ModelSerializer):
    actor = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = ["id", "actor", "action", "target_type", "target_id", "metadata", "created_at"]

    def get_actor(self, a):
        if a.actor is None:
            return "system"
        return f"@{a.actor.tg_username}" if a.actor.tg_username else str(a.actor.telegram_id or a.actor.username)


class AuditLogView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        qs = AuditLog.objects.select_related("actor").order_by("-created_at", "-id")
        if a := request.query_params.get("action"):
            qs = qs.filter(action__startswith=a)
        return paginate(self, request, qs, AuditSerializer)
