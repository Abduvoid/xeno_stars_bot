"""Bot theme (premium emoji / sticker ids): public read, superadmin-only write, strict validation."""
import pytest

from apps.dashboard.models import AuditLog
from tests.conftest import client_for

pytestmark = pytest.mark.django_db


def test_public_read_has_slots(client):
    r = client.get("/api/public/theme/").json()
    assert r["emoji"] == {} and r["stickers"] == {}
    assert r["slots"]["emoji"]["star"] == "⭐" and "welcome" in r["slots"]["stickers"]


def test_superadmin_sets_and_clears(superadmin, client):
    c = client_for(superadmin)
    r = c.put("/api/admin/theme/", {"emoji": {"star": "5368324170671202286"},
                                    "stickers": {"welcome": "CAACAgIAAxkBAAEBc2Fn"}}, format="json")
    assert r.status_code == 200
    assert client.get("/api/public/theme/").json()["emoji"] == {"star": "5368324170671202286"}
    c.put("/api/admin/theme/", {"emoji": {"star": ""}}, format="json")
    t = client.get("/api/public/theme/").json()
    assert t["emoji"] == {} and t["stickers"] == {"welcome": "CAACAgIAAxkBAAEBc2Fn"}
    assert AuditLog.objects.filter(action="theme.update").count() == 2


@pytest.mark.parametrize("body", [
    {"emoji": {"nope": "123"}}, {"emoji": {"star": "abc"}}, {"emoji": {"star": 123}},
    {"stickers": {"welcome": "bad id with spaces"}}, {"colors": {}}, {}, {"emoji": []},
])
def test_rejects_bad_input(superadmin, body):
    assert client_for(superadmin).put("/api/admin/theme/", body, format="json").status_code == 400


def test_staff_cannot_write(staff):
    assert client_for(staff).put("/api/admin/theme/", {"emoji": {"star": "1"}}, format="json").status_code == 403
