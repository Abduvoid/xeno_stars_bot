from django.db.models import ProtectedError
from rest_framework import serializers, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.dashboard.store import audit
from apps.users.permissions import IsSuperAdmin
from apps.notifications import telegram
from apps.wallet.errors import ServiceError
from . import catalog
from .models import Gift


class GiftSerializer(serializers.ModelSerializer):
    price = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    is_available = serializers.SerializerMethodField()

    def get_price(self, g):
        return catalog.price_of(g) or g.price

    def get_image_url(self, g):
        return g.image_url or (f"/api/public/gift/{g.pk}/image/" if g.thumb_file_id else "")

    def get_is_available(self, g):
        return g.is_available and g.in_stock and catalog.price_of(g) is not None

    class Meta:
        model = Gift
        fields = ["id", "name", "description", "image_url", "category", "price", "is_available"]


class AdminGiftSerializer(serializers.ModelSerializer):
    price = serializers.IntegerField(min_value=1)

    class Meta:
        model = Gift
        fields = ["id", "name", "description", "image_url", "category", "price", "is_available",
                  "supplier", "supplier_ref", "sort_order", "star_count", "auto_price", "in_stock"]
        read_only_fields = ["star_count", "in_stock"]

    def to_representation(self, g):
        data = super().to_representation(g)
        data["price"] = catalog.price_of(g) or g.price
        return data

    def update(self, g, validated):
        if "price" in validated and "auto_price" not in validated:
            validated["auto_price"] = False  # a typed price wins over the automatic one
        return super().update(g, validated)


class GiftListView(APIView):
    def get(self, request):
        qs = Gift.objects.filter(in_stock=True)
        if q := request.query_params.get("q"):
            qs = qs.filter(name__icontains=q)
        if c := request.query_params.get("category"):
            qs = qs.filter(category=c)
        cats = sorted(set(Gift.objects.filter(in_stock=True).exclude(category="").values_list("category", flat=True)))
        return Response({"categories": cats, "gifts": GiftSerializer(qs, many=True).data})


class GiftSyncView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request):
        try:
            res = catalog.sync()
        except telegram.TelegramError:
            raise ServiceError("Telegram'dan gift ro'yxatini olib bo'lmadi", "gifts_unavailable", 502)
        except ValueError:
            raise ServiceError("Avval Stars narxi va gift ustamasini belgilang", "price_not_configured", 409)
        audit(request.user, "gift.sync", **res)
        return Response(res)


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
