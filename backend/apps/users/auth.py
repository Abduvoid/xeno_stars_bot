from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from rest_framework import authentication, exceptions

_signer = signing.TimestampSigner(salt="starly.api.token")


def issue_token(user) -> str:
    return _signer.sign(str(user.pk))


class SignedTokenAuthentication(authentication.BaseAuthentication):
    """Bearer token issued only after initData validation. Never trusts client-supplied IDs."""

    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return None
        try:
            pk = _signer.unsign(header[7:], max_age=settings.API_TOKEN_MAX_AGE)
            user = get_user_model().objects.get(pk=int(pk))
        except (signing.BadSignature, get_user_model().DoesNotExist, ValueError):
            raise exceptions.AuthenticationFailed("Invalid or expired token")
        if not user.is_active or user.is_blocked:
            raise exceptions.AuthenticationFailed("Account disabled")
        return (user, None)

    def authenticate_header(self, request):
        return "Bearer"
