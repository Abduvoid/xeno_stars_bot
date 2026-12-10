import pytest
from apps.dashboard.models import AuditLog
from apps.payments.models import Deposit
from apps.wallet.models import Wallet, WalletTransaction
from conftest import client_for


def balance(u):
    w = Wallet.objects.filter(user=u).first()
    return w.balance if w else 0


def make_review(user, card, png, amount=50_000):
    c = client_for(user)
    d = c.post("/api/wallet/topup/", {"card_id": card.id, "amount": amount}, format="json")
    assert d.status_code == 201, d.data
    r = c.post(f"/api/wallet/deposits/{d.data['id']}/receipt/", {"receipt": png}, format="multipart")
    assert r.status_code == 200, r.data
    return d.data["id"]


def test_topup_flow_and_no_credit_before_approval(user, card, png):
    dep = make_review(user, card, png)
    assert Deposit.objects.get(public_id=dep).status == "under_review"
    assert balance(user) == 0


def test_receipt_upload_alone_never_credits(user, card, png):
    make_review(user, card, png)
    assert not WalletTransaction.objects.exists()


def test_amount_limits_enforced(user, card):
    c = client_for(user)
    assert c.post("/api/wallet/topup/", {"card_id": card.id, "amount": 5}, format="json").status_code == 400
    assert c.post("/api/wallet/topup/", {"card_id": card.id, "amount": 10**12}, format="json").status_code == 400
    assert c.post("/api/wallet/topup/", {"card_id": card.id, "amount": 1000.5}, format="json").status_code == 400


def test_inactive_card_not_listed_or_usable(user, card):
    card.is_default = False; card.is_active = False; card.save()
    c = client_for(user)
    assert c.get("/api/cards/").data == []
    assert c.post("/api/wallet/topup/", {"card_id": card.id, "amount": 50_000}, format="json").status_code == 404


def test_approve_credits_exactly_once(user, staff, card, png):
    dep = make_review(user, card, png)
    s = client_for(staff)
    r1 = s.post(f"/api/admin/deposits/{dep}/approve/")
    r2 = s.post(f"/api/admin/deposits/{dep}/approve/")
    assert r1.status_code == r2.status_code == 200
    assert (r1.data["credited_now"], r2.data["credited_now"]) == (True, False)
    assert balance(user) == 50_000
    assert WalletTransaction.objects.filter(tx_type="deposit").count() == 1
    assert AuditLog.objects.filter(action="deposit.approve").exists()


def test_admin_may_approve_pending_without_receipt(user, staff, card):
    # The admin saw the money in the bank app (e.g. an SMS the matcher could not pair): no receipt needed.
    c = client_for(user)
    d = c.post("/api/wallet/topup/", {"card_id": card.id, "amount": 50_000}, format="json").data["id"]
    assert client_for(staff).post(f"/api/admin/deposits/{d}/approve/").status_code == 200
    assert client_for(staff).post(f"/api/admin/deposits/{d}/approve/").status_code == 200  # idempotent
    assert balance(user) == 50_000


def test_reject_then_approve_fails(user, staff, card, png):
    dep = make_review(user, card, png)
    s = client_for(staff)
    assert s.post(f"/api/admin/deposits/{dep}/reject/", {"reason": "no match"}, format="json").status_code == 200
    assert s.post(f"/api/admin/deposits/{dep}/approve/").status_code == 409
    assert balance(user) == 0


def test_regular_user_cannot_approve_or_list(user, other, card, png):
    dep = make_review(user, card, png)
    for c in (client_for(user), client_for(other)):
        assert c.post(f"/api/admin/deposits/{dep}/approve/").status_code == 403
        assert c.get("/api/admin/deposits/").status_code == 403
    assert balance(user) == 0


def test_user_cannot_touch_others_deposit(user, other, card):
    d = client_for(user).post("/api/wallet/topup/", {"card_id": card.id, "amount": 50_000}, format="json").data["id"]
    assert client_for(other).post(f"/api/wallet/deposits/{d}/cancel/").status_code == 404


def test_cancel_only_when_pending(user, card, png):
    c = client_for(user)
    d = c.post("/api/wallet/topup/", {"card_id": card.id, "amount": 50_000}, format="json").data["id"]
    assert c.post(f"/api/wallet/deposits/{d}/cancel/").data["status"] == "cancelled"
    assert c.post(f"/api/wallet/deposits/{d}/receipt/", {"receipt": png}, format="multipart").status_code == 409


def test_fake_receipt_rejected(user, card):
    from django.core.files.uploadedfile import SimpleUploadedFile
    c = client_for(user)
    d = c.post("/api/wallet/topup/", {"card_id": card.id, "amount": 50_000}, format="json").data["id"]
    bad = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
    assert c.post(f"/api/wallet/deposits/{d}/receipt/", {"receipt": bad}, format="multipart").status_code == 400


def test_wallet_and_transactions_endpoints(user, staff, card, png):
    dep = make_review(user, card, png)
    client_for(staff).post(f"/api/admin/deposits/{dep}/approve/")
    c = client_for(user)
    assert c.get("/api/wallet/").data["balance"] == 50_000
    tx = c.get("/api/wallet/transactions/").data
    assert len(tx) == 1 and tx[0]["amount"] == 50_000
