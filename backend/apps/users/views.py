import hmac

from django.conf import settings
from django.db import transaction
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users.auth import issue_token
from apps.users.models import User
from apps.users.telegram_auth import InitDataError, validate_init_data
from apps.wallet.errors import ServiceError


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["telegram_id", "tg_username", "first_name", "photo_url", "phone", "date_joined", "is_staff", "is_superuser"]


def normalize_phone(raw) -> str:
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit())
    return f"+{digits}" if 7 <= len(digits) <= 15 else ""


def upsert_telegram_user(tid, username="", first_name="", photo_url=""):
    with transaction.atomic():
        user, created = User.objects.get_or_create(telegram_id=tid, defaults={"username": f"tg_{tid}"})
        user.tg_username = (username or "")[:64]
        user.first_name = (first_name or "")[:150]
        user.photo_url = (photo_url or "")[:200]
        if settings.ADMIN_TELEGRAM_ID and str(tid) == str(settings.ADMIN_TELEGRAM_ID):
            user.is_staff = user.is_superuser = True  # server-side check against env
        user.save()
    return user, created


class TelegramAuthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        if not settings.BOT_TOKEN:
            raise ServiceError("Bot token not configured", "not_configured", 503)
        try:
            tg = validate_init_data(request.data.get("init_data", ""), settings.BOT_TOKEN, settings.INITDATA_MAX_AGE)
        except InitDataError:
            raise ServiceError("Invalid Telegram data", "invalid_init_data", 401)
        user, _ = upsert_telegram_user(int(tg["id"]), tg.get("username", ""), tg.get("first_name", ""),
                                    tg.get("photo_url", ""))
        if user.is_blocked or not user.is_active:
            raise ServiceError("Account disabled", "blocked", 403)
        return Response({"token": issue_token(user), "profile": ProfileSerializer(user).data})


class ProfileView(APIView):
    def get(self, request):
        return Response(ProfileSerializer(request.user).data)


class BotAuthView(APIView):
    """Service-to-service: the bot (which receives trusted updates from Telegram) obtains a user token.
    Protected by a shared secret; not reachable with user credentials."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def post(self, request):
        secret = settings.BOT_API_SECRET
        if not secret:
            raise ServiceError("Bot API not configured", "not_configured", 503)
        given = request.headers.get("X-Bot-Secret", "")
        if not hmac.compare_digest(given.encode(), secret.encode()):
            raise ServiceError("Forbidden", "forbidden", 403)
        try:
            tid = int(request.data["telegram_id"])
        except (KeyError, ValueError, TypeError):
            raise ServiceError("telegram_id required", "bad_request")
        user, created = upsert_telegram_user(tid, request.data.get("username", ""), request.data.get("first_name", ""))
        if request.data.get("ref"):
            referrals.attach(user, str(request.data["ref"]), created)
        if "phone" in request.data:
            # The bot sends this only for a contact Telegram itself attached to the user's own account.
            phone = normalize_phone(request.data.get("phone"))
            if not phone:
                raise ServiceError("Invalid phone number", "bad_phone")
            User.objects.filter(pk=user.pk).update(phone=phone)
            user.phone = phone
        if user.is_blocked or not user.is_active:
            raise ServiceError("Account disabled", "blocked", 403)
        return Response({"token": issue_token(user), "profile": ProfileSerializer(user).data})


from pathlib import Path  # noqa: E402

from django.http import FileResponse, Http404  # noqa: E402
from rest_framework.throttling import ScopedRateThrottle  # noqa: E402

from apps.users import recipients, referrals  # noqa: E402


class ResolveRecipientView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "resolve"

    def post(self, request):
        return Response(recipients.resolve(str(request.data.get("username", ""))).as_dict())


class AvatarLookupView(APIView):
    """Lightweight public endpoint for typing previews: returns name + photo_url without Bot API getChat."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "preview"

    def get(self, request):
        username = str(request.query_params.get("username", "")).strip().lstrip("@")
        name, photo = recipients.quick_lookup(username)
        return Response({"display_name": name, "photo_url": photo or None})


class AvatarView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, username):
        path = Path(settings.MEDIA_ROOT) / "avatars" / f"{username.lower()}.jpg"
        if not path.exists():
            raise Http404
        resp = FileResponse(path.open("rb"), content_type="image/jpeg")
        resp["Cache-Control"] = "public, max-age=3600"
        return resp


class ReferralView(APIView):
    def get(self, request):
        return Response(referrals.summary(request.user))
