from rest_framework import serializers, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.dashboard import store
from apps.dashboard.store import audit
from apps.users.permissions import IsSuperAdmin
from .models import StarsPackage


class PackageSerializer(serializers.ModelSerializer):
    quantity = serializers.IntegerField(min_value=1)

    class Meta:
        model = StarsPackage
        fields = ["id", "quantity", "is_active", "sort_order"]


class PackagesView(APIView):
    def get(self, request):
        unit = store.get_int("stars_unit_price")  # DB only; None => storefront shows "not configured"
        return Response({"unit_price": unit, "min_qty": store.get_int("stars_min_qty"),
                         "max_qty": store.get_int("stars_max_qty"),
                         "packages": [{"id": p.id, "quantity": p.quantity, "price": p.quantity * unit}
                                      for p in StarsPackage.objects.filter(is_active=True)] if unit else []})


class AdminPackageViewSet(viewsets.ModelViewSet):
    permission_classes = [IsSuperAdmin]
    serializer_class = PackageSerializer
    queryset = StarsPackage.objects.all()
    pagination_class = None

    def perform_create(self, s): audit(self.request.user, "stars_package.create", s.save())
    def perform_update(self, s): audit(self.request.user, "stars_package.update", s.save())
    def perform_destroy(self, i): audit(self.request.user, "stars_package.delete", quantity=i.quantity); i.delete()
