import pytest

from apps.dashboard import store
from apps.market import nfts, services
from apps.market.models import Listing
from apps.notifications.models import Notification
from apps.wallet import services as wallet
from apps.wallet.errors import InsufficientFunds, ServiceError
from apps.wallet.models import Wallet, WalletTransaction as Tx
from conftest import client_for

NFT = {"name": "PlushPepe-7", "title": "Plush Pepe", "number": 7, "model": "Frozen", "center_color": 1, "edge_color": 2, "file_id": ""}


@pytest.fixture
def owners(db, monkeypatch, settings):
    settings.ADMIN_TELEGRAM_ID = "999"
    have = {1: [NFT]}
    monkeypatch.setattr(nfts, "user_nfts", lambda u, fresh=False: have.get(u.telegram_id, []))
    store.set_int("nft_fee_percent", 10)
    return have


def bal(u):
    return Wallet.objects.get(user=u).balance


def fund(u, n):
    wallet.credit(u, n, Tx.Type.DEPOSIT, key=f"t:{u.pk}:{n}")


@pytest.mark.parametrize("payer,total,gets", [("seller", 100_000, 90_000), ("buyer", 110_000, 100_000)])
def test_money_is_held_until_transfer_confirmed(owners, user, other, payer, total, gets):
    x = services.create_listing(user, NFT["name"], 100_000, payer)
    fund(other, 200_000)
    services.buy(other, x.public_id, total)
    services.buy(other, x.public_id, total)  # repeated tap: still one debit
    assert bal(other) == 200_000 - total and not Wallet.objects.filter(user=user, balance__gt=0).exists()
    services.confirm_received(other, x.public_id)
    services.complete(x.public_id, "again")
    assert bal(user) == gets and services.withdrawable(user) == gets
    assert Notification.objects.filter(kind="nft_payout").count() == 1


def test_buyer_rules(owners, user, other):
    x = services.create_listing(user, NFT["name"], 50_000, "seller")
    with pytest.raises(InsufficientFunds):
        services.buy(other, x.public_id, 50_000)
    other.tg_username = ""
    with pytest.raises(ServiceError) as e:
        services.buy(other, x.public_id, 50_000)
    assert e.value.code == "username_required"
    with pytest.raises(ServiceError) as e:
        services.buy(user, x.public_id, 50_000)
    assert e.value.code == "own_listing"
    assert Listing.objects.get().status == "active"


def test_listing_requires_ownership_and_configured_fee(owners, user, other):
    with pytest.raises(ServiceError) as e:
        services.create_listing(other, NFT["name"], 1000, "seller")
    assert e.value.code == "nft_not_owned"
    services.create_listing(user, NFT["name"], 1000, "seller")
    with pytest.raises(ServiceError):
        services.create_listing(user, NFT["name"], 2000, "seller")  # already listed


def test_gone_nft_cannot_be_bought(owners, user, other):
    x = services.create_listing(user, NFT["name"], 1000, "seller")
    fund(other, 5000)
    owners[1] = []
    with pytest.raises(ServiceError) as e:
        services.buy(other, x.public_id, 1000)
    assert e.value.code == "nft_gone" and bal(other) == 5000


def test_verify_and_refund(owners, user, other, superadmin):
    x = services.create_listing(user, NFT["name"], 1000, "seller")
    fund(other, 5000)
    services.buy(other, x.public_id, 1000)
    with pytest.raises(ServiceError) as e:
        services.verify_transfer(user, x.public_id)
    assert e.value.code == "not_transferred"
    services.refund(superadmin, x.public_id)
    services.refund(superadmin, x.public_id)
    assert bal(other) == 5000 and services.withdrawable(user) == 0


def test_only_earnings_are_withdrawable(owners, user, other, superadmin):
    fund(user, 70_000)  # a deposit can never be withdrawn
    card = "8600123412341234"
    with pytest.raises(ServiceError):
        services.request_withdrawal(user, 1000, card, "k" * 10)
    x = services.create_listing(user, NFT["name"], 100_000, "buyer")
    fund(other, 110_000)
    services.buy(other, x.public_id, 110_000)
    services.confirm_received(other, x.public_id)
    w = services.request_withdrawal(user, 100_000, card, "a" * 10)
    assert services.request_withdrawal(user, 100_000, card, "a" * 10).pk == w.pk
    assert bal(user) == 70_000 and services.withdrawable(user) == 0
    services.process_withdrawal(superadmin, w.public_id, False)
    assert bal(user) == 170_000 and services.withdrawable(user) == 100_000
    w2 = services.request_withdrawal(user, 100_000, card, "b" * 10)
    services.process_withdrawal(superadmin, w2.public_id, True)
    with pytest.raises(ServiceError):
        services.process_withdrawal(superadmin, w2.public_id, False)
    assert bal(user) == 70_000


def test_api_hides_private_fields_and_guards_admin(owners, user, other):
    r = client_for(user).post("/api/market/listings/", {"gift_name": NFT["name"], "price": 1000, "fee_payer": "seller"}, format="json")
    assert r.status_code == 201
    row = client_for(other).get("/api/market/listings/").json()["items"][0]
    assert "seller_amount" not in row and "seller_username" not in row and row["role"] is None
    assert client_for(other).get("/api/admin/market/").status_code == 403
    assert client_for(user).get("/api/market/my-nfts/").json()["nfts"][0]["listing"]["price"] == 1000


@pytest.mark.parametrize("fee_payer,mover,total,gets", [("seller", "seller", 100_000, 90_000), ("seller", "buyer", 105_000, 95_000),
                                                        ("buyer", "buyer", 115_000, 105_000)])
def test_transfer_fee_is_paid_by_the_chosen_side(owners, user, fee_payer, mover, total, gets):
    store.set_int("nft_transfer_stars", 25)
    store.set_int("stars_unit_price", 200)
    x = services.create_listing(user, NFT["name"], 100_000, fee_payer, mover)
    assert (x.buyer_total, x.seller_amount, x.fee, x.transfer_cost) == (total, gets, 10_000, 5_000)
