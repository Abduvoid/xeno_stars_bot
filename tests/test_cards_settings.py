from apps.cards.models import BankCard
from conftest import client_for

PAYLOAD = {"name": "N", "bank_name": "B", "card_number": "8600 1111 2222 3333", "holder_name": "H"}


def test_only_superadmin_manages_cards(user, staff, superadmin):
    assert client_for(user).post("/api/admin/cards/", PAYLOAD, format="json").status_code == 403
    assert client_for(staff).post("/api/admin/cards/", PAYLOAD, format="json").status_code == 403
    r = client_for(superadmin).post("/api/admin/cards/", PAYLOAD, format="json")
    assert r.status_code == 201 and r.data["card_number"] == "8600111122223333"


def test_card_validation(superadmin):
    c = client_for(superadmin)
    assert c.post("/api/admin/cards/", {**PAYLOAD, "card_number": "123"}, format="json").status_code == 400
    assert c.post("/api/admin/cards/", {**PAYLOAD, "min_payment": 9, "max_payment": 1}, format="json").status_code == 400


def test_single_default_card(superadmin):
    c = client_for(superadmin)
    a = c.post("/api/admin/cards/", {**PAYLOAD, "is_default": True}, format="json").data["id"]
    b = c.post("/api/admin/cards/", {**PAYLOAD, "is_default": True}, format="json").data["id"]
    assert BankCard.objects.get(pk=b).is_default and not BankCard.objects.get(pk=a).is_default
    assert c.post(f"/api/admin/cards/{a}/set-default/").status_code == 200
    assert BankCard.objects.filter(is_default=True).count() == 1


def test_delete_unused_ok_used_blocked(superadmin, user, card):
    c = client_for(superadmin)
    free = c.post("/api/admin/cards/", PAYLOAD, format="json").data["id"]
    assert c.delete(f"/api/admin/cards/{free}/").status_code == 204
    client_for(user).post("/api/wallet/topup/", {"card_id": card.id, "amount": 50_000}, format="json")
    assert c.delete(f"/api/admin/cards/{card.id}/").status_code == 409
    assert BankCard.objects.filter(pk=card.id).exists()


def test_str_never_contains_full_number(card):
    assert card.card_number not in str(card) and card.masked.endswith("1234")


def test_settings_editable_by_superadmin_only(user, superadmin):
    assert client_for(user).get("/api/admin/settings/").status_code == 403
    c = client_for(superadmin)
    assert c.get("/api/admin/settings/").data["stars_unit_price"] == 190
    assert c.put("/api/admin/settings/", {"stars_unit_price": 200}, format="json").data["stars_unit_price"] == 200
    assert c.put("/api/admin/settings/", {"stars_unit_price": 1.5}, format="json").status_code == 400
    assert c.put("/api/admin/settings/", {"stars_unit_price": 0}, format="json").status_code == 400
    assert c.put("/api/admin/settings/", {"nope": 1}, format="json").status_code == 400
    assert c.get("/api/admin/settings/").data["premium_1m_price"] is None  # admin must configure
