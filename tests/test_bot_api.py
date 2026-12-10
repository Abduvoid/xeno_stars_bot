import pytest
from rest_framework.test import APIClient
from apps.users.models import User


def bot_post(data, secret="test-bot-secret"):
    c = APIClient()
    return c.post("/api/bot/auth/", data, format="json", HTTP_X_BOT_SECRET=secret)


@pytest.mark.django_db
def test_bot_auth_creates_user_and_token_works():
    r = bot_post({"telegram_id": 77, "username": "zed", "first_name": "Zed"})
    assert r.status_code == 200 and User.objects.get(telegram_id=77).tg_username == "zed"
    c = APIClient(); c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['token']}")
    assert c.get("/api/wallet/").data["balance"] == 0


@pytest.mark.django_db
@pytest.mark.parametrize("secret", ["", "wrong", "test-bot-secre"])
def test_bot_auth_rejects_bad_secret(secret):
    assert bot_post({"telegram_id": 77}, secret).status_code == 403
    assert not User.objects.exists()


@pytest.mark.django_db
def test_bot_auth_validates_body_and_admin_id():
    assert bot_post({"telegram_id": "abc"}).status_code == 400
    assert bot_post({}).status_code == 400
    bot_post({"telegram_id": 999}); bot_post({"telegram_id": 5})
    assert User.objects.get(telegram_id=999).is_superuser and not User.objects.get(telegram_id=5).is_staff


@pytest.mark.django_db
def test_bot_auth_blocked_user():
    User.objects.create(username="tg_8", telegram_id=8, is_blocked=True)
    assert bot_post({"telegram_id": 8}).status_code == 403


@pytest.mark.django_db
def test_public_settings_from_db_and_no_secrets(superadmin):
    from conftest import client_for
    c = APIClient()
    d = c.get("/api/public/settings/").data
    assert d["stars_unit_price"] == 190 and d["premium_1m_price"] is None and d["admin_username"] == "aexar_tm"
    client_for(superadmin).put("/api/admin/settings/", {"stars_unit_price": 205, "premium_1m_price": 60000}, format="json")
    d = c.get("/api/public/settings/").data
    assert d["stars_unit_price"] == 205 and d["premium_1m_price"] == 60000
    assert "123456:TEST-TOKEN" not in str(d) and "test-bot-secret" not in str(d)
