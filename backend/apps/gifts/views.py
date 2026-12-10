from django.db.models import ProtectedError
from rest_framework import serializers, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.dashboard.store import audit
from apps.users.permissions import IsSuperAdmin
from apps.wallet.errors import ServiceError
from .models import Gift


class GiftSerializer(serializers.ModelSerializer):
    class Meta:
        model = Gift
        fields = ["id", "name", "description", "image_url", "category", "price", "is_available"]


class AdminGiftSerializer(serializers.ModelSerializer):
    price = serializers.IntegerField(min_value=1)

    class Meta:
        model = Gift
        fields = ["id", "name", "description", "image_url", "category", "price", "is_available",
                  "supplier", "supplier_ref", "sort_order"]


class GiftListView(APIView):
    def get(self, request):
        qs = Gift.objects.all()
        if q := request.query_params.get("q"):
            qs = qs.filter(name__icontains=q)
        if c := request.query_params.get("category"):
            qs = qs.filter(category=c)
        cats = sorted(set(Gift.objects.exclude(category="").values_list("category", flat=True)))
        return Response({"categories": cats, "gifts": GiftSerializer(qs, many=True).data})


class AdminGiftViewSet(viewsets.ModelViewSet):
    permission_classes = [IsSuperAdmin]
    serializer_class = AdminGiftSerializer
    queryset = Gift.objects.all()
    pagination_class = None

    def perform_create(self, s): audit(self.request.user, "gift.create", s.save())
    def perform_update(self, s): audit(self.request.user, "gift.update", s.save())

    def destroy(self, request, *args, **kwargs):
        gift = self.get_object()
        name = gift.name
        try:
            gift.delete()
        except ProtectedError:
            raise ServiceError("Gift has orders; mark it unavailable instead", "gift_in_use", 409)
        audit(request.user, "gift.delete", name=name)
        return Response(status=204)
