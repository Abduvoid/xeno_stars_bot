from django.db.models import ProtectedError
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.dashboard.store import audit
from apps.users.permissions import IsSuperAdmin
from apps.wallet.errors import ServiceError
from .models import BankCard


class PublicCardSerializer(serializers.ModelSerializer):
    class Meta:
        model = BankCard
        fields = ["id", "name", "bank_name", "card_number", "holder_name", "instructions",
                  "is_default", "min_payment", "max_payment"]


class AdminCardSerializer(serializers.ModelSerializer):
    card_number = serializers.CharField(max_length=19)  # spaces allowed on input, stripped in validate

    class Meta:
        model = BankCard
        fields = ["id", "name", "bank_name", "card_number", "holder_name", "instructions", "is_active",
                  "is_default", "priority", "min_payment", "max_payment"]
        # model.save() swaps the default; the DB partial-unique constraint still guarantees only one
        extra_kwargs = {"is_default": {"validators": []}}

    def validate_card_number(self, v):
        v = v.replace(" ", "")
        if not (v.isdigit() and len(v) == 16):
            raise serializers.ValidationError("Card number must be 16 digits")
        return v

    def validate(self, a):
        inst = self.instance
        mn = a.get("min_payment", getattr(inst, "min_payment", None))
        mx = a.get("max_payment", getattr(inst, "max_payment", None))
        if mn is not None and mx is not None and mn > mx:
            raise serializers.ValidationError("min_payment cannot exceed max_payment")
        active = a.get("is_active", getattr(inst, "is_active", True))
        default = a.get("is_default", getattr(inst, "is_default", False))
        if default and not active:
            raise serializers.ValidationError("Default card must be active")
        return a


class ActiveCardsView(APIView):
    def get(self, request):
        return Response(PublicCardSerializer(BankCard.objects.filter(is_active=True), many=True).data)


class AdminCardViewSet(viewsets.ModelViewSet):
    permission_classes = [IsSuperAdmin]
    serializer_class = AdminCardSerializer
    queryset = BankCard.objects.all()
    pagination_class = None

    def perform_create(self, s):
        c = s.save(); audit(self.request.user, "card.create", c, masked=c.masked)

    def perform_update(self, s):
        c = s.save(); audit(self.request.user, "card.update", c, masked=c.masked)

    def destroy(self, request, *args, **kwargs):
        card = self.get_object()
        masked = card.masked
        try:
            card.delete()
        except ProtectedError:
            raise ServiceError("Card has deposits; disable it instead", "card_in_use", 409)
        audit(request.user, "card.delete", masked=masked)
        return Response(status=204)

    @action(detail=True, methods=["post"], url_path="set-default")
    def set_default(self, request, pk=None):
        card = self.get_object()
        if not card.is_active:
            raise ServiceError("Card is disabled", "card_inactive")
        card.is_default = True
        card.save()
        audit(request.user, "card.set_default", card)
        return Response(AdminCardSerializer(card).data)
