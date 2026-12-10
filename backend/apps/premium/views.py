from django.conf import settings
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services


class PlansView(APIView):
    def get(self, request):
        return Response({"plans": services.plans(), "admin_username": settings.ADMIN_USERNAME})
