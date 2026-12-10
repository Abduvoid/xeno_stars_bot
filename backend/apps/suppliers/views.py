import json

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.wallet.errors import ServiceError
from .callbacks import handle_callback


@csrf_exempt
@require_POST
def supplier_callback(request, slug):
    headers = {k: v for k, v in request.headers.items()}
    try:
        result = handle_callback(slug, headers, request.body)
    except ServiceError as e:
        return JsonResponse({"error": {"code": e.code, "message": e.message}}, status=e.http_status)
    return JsonResponse({"ok": True, "result": result})
