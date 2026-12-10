import time
import pytest
from rest_framework.test import APIClient
from apps.users.models import User
from apps.users.telegram_auth import InitDataError, validate_init_data
from conftest import BOT_TOKEN, make_init_data

TG = {"id": 555, "first_name": "Ann", "username": "ann"}


def test_validate_ok():
    assert validate_init_data(make_init_data(TG), BOT_TOKEN)["id"] == 555


def test_tampered_rejected():
    with pytest.raises(InitDataError):
        validate_init_data(make_init_data(TG, tamper=True), BOT_TOKEN)


def test_wrong_token_rejected():
    with pytest.raises(InitDataError):
        validate_init_data(make_init_data(TG, token="1:OTHER"), BOT_TOKEN)


def test_expired_rejected():
    with pytest.raises(InitDataError):
        validate_init_data(make_init_data(TG, auth_date=int(time.time()) - 7200), BOT_TOKEN, max_age=3600)


def test_missing_hash_rejected():
    with pytest.raises(InitDataError):
        validate_init_data("auth_date=1&user=%7B%7D", BOT_TOKEN)


@pytest.mark.django_db
def test_register_and_profile():
    c = APIClient()
    r = c.post("/api/auth/telegram/", {"init_data": make_init_data(TG)}, format="json")
    assert r.status_code == 200
    assert User.objects.get(telegram_id=555).tg_username == "ann"
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['token']}")
    assert c.get("/api/user/profile/").data["telegram_id"] == 555
    r2 = c.post("/api/auth/telegram/", {"init_data": make_init_data(TG)}, format="json")
    assert User.objects.filter(telegram_id=555).count() == 1  # no duplicate registration
    assert r2.status_code == 200


@pytest.mark.django_db
def test_bad_init_data_401_and_no_user():
    r = APIClient().post("/api/auth/telegram/", {"init_data": make_init_data(TG, tamper=True)}, format="json")
    assert r.status_code == 401 and not User.objects.exists()


@pytest.mark.django_db
def test_unauthenticated_and_forged_token():
    assert APIClient().get("/api/wallet/").status_code == 401
    c = APIClient(); c.credentials(HTTP_AUTHORIZATION="Bearer 1:forged")
    assert c.get("/api/wallet/").status_code == 401
    c.credentials(HTTP_AUTHORIZATION="Bearer 1"); assert c.get("/api/wallet/").status_code == 401


@pytest.mark.django_db
def test_admin_id_gets_superadmin_others_do_not():
    c = APIClient()
    c.post("/api/auth/telegram/", {"init_data": make_init_data({"id": 999, "first_name": "Root"})}, format="json")
    c.post("/api/auth/telegram/", {"init_data": make_init_data(TG)}, format="json")
    assert User.objects.get(telegram_id=999).is_superuser
    assert not User.objects.get(telegram_id=555).is_staff


@pytest.mark.django_db
def test_blocked_user_rejected(user):
    from conftest import client_for
    c = client_for(user)
    user.is_blocked = True; user.save()
    assert c.get("/api/wallet/").status_code == 401
