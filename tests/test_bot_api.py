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


@pytest.mark.django_db
def test_bot_saves_the_shared_phone_and_admin_sees_it(superadmin):
    r = bot_post({"telegram_id": 77, "first_name": "Zed", "phone": "998 90 123-45-67"})
    assert r.status_code == 200 and r.data["profile"]["phone"] == "+998901234567"
    bot_post({"telegram_id": 77, "first_name": "Zed"})  # a later login without a phone keeps the number
    u = User.objects.get(telegram_id=77)
    assert u.phone == "+998901234567"
    admin = APIClient(); admin.force_authenticate(superadmin)
    assert admin.get(f"/api/admin/users/{u.pk}/").data["phone"] == "+998901234567"
    found = admin.get("/api/admin/users/?q=90123").data
    assert [x["telegram_id"] for x in found["results"]] == [77]


@pytest.mark.django_db
@pytest.mark.parametrize("phone", ["", "abc", "12", "1" * 20])
def test_bot_rejects_a_bad_phone(phone):
    assert bot_post({"telegram_id": 77, "phone": phone}).status_code == 400
    assert not User.objects.filter(telegram_id=77).exclude(phone="").exists()


@pytest.mark.django_db
def test_users_cannot_set_a_phone_themselves(user):
    c = APIClient(); c.force_authenticate(user)
    c.post("/api/user/profile/", {"phone": "+998901234567"}, format="json")
    user.refresh_from_db()
    assert user.phone == ""
