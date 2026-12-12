from django.db.models import Q
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.dashboard import store
from apps.users.permissions import IsSuperAdmin
from apps.wallet.errors import ServiceError
from . import nfts, services
from .models import Listing, Withdrawal

S = Listing.Status


def listing_data(x, me=None, admin=False) -> dict:
    d = {"id": str(x.public_id), "name": x.gift_name, "title": x.title, "number": x.number, "model": x.model_name,
         "center_color": x.center_color, "edge_color": x.edge_color, "price": x.price, "fee_payer": x.fee_payer,
         "fee_percent": x.fee_percent, "transfer_payer": x.transfer_payer, "transfer_stars": x.transfer_stars,
         "transfer_cost": x.transfer_cost, "buyer_total": x.buyer_total, "status": x.status, "created_at": x.created_at}
    mine = me is not None and x.seller_id == me.pk
    bought = me is not None and x.buyer_id == me.pk
    d["role"] = "seller" if mine else "buyer" if bought else None
    if mine or admin:
        d.update(seller_amount=x.seller_amount, fee=x.fee, buyer_username=x.buyer.tg_username if x.buyer_id else None)
    if admin:
        d.update(seller_username=x.seller.tg_username, seller_tg=x.seller.telegram_id,
                 buyer_tg=x.buyer.telegram_id if x.buyer_id else None)
    return d


def withdrawal_data(w, admin=False) -> dict:
    d = {"id": str(w.public_id), "amount": w.amount, "card_last4": w.card_number[-4:], "status": w.status, "created_at": w.created_at}
    if admin:
        d.update(card_number=w.card_number, username=w.user.tg_username, telegram_id=w.user.telegram_id)
    return d


class MyNftsView(APIView):
    def get(self, request):
        items = nfts.user_nfts(request.user)
        open_ = {x.gift_name: x for x in Listing.objects.filter(seller=request.user, status__in=[S.ACTIVE, S.AWAITING])
                 .select_related("buyer")}
        stars, cost = services.transfer_fee()
        return Response({
            "fee_percent": store.get_int("nft_fee_percent"), "transfer_stars": stars, "transfer_cost": cost,
            "nfts": [{**{k: v for k, v in n.items() if k != "file_id"},
                      "listing": listing_data(open_[n["name"]], request.user) if n["name"] in open_ else None} for n in items],
        })


class ListingsView(APIView):
    def get(self, request):
        qs = Listing.objects.filter(status=S.ACTIVE).select_related("buyer")[:100]
        return Response({"fee_percent": store.get_int("nft_fee_percent"), "items": [listing_data(x, request.user) for x in qs]})

    def post(self, request):
        x = services.create_listing(request.user, request.data.get("gift_name"), request.data.get("price"),
                                    request.data.get("fee_payer"),
                                    request.data.get("transfer_payer", "seller"))
        return Response(listing_data(x, request.user), status=201)


class DealsView(APIView):
    def get(self, request):
        qs = (Listing.objects.filter(Q(seller=request.user, buyer__isnull=False) | Q(buyer=request.user))
              .select_related("buyer")[:100])
        return Response([listing_data(x, request.user) for x in qs])


class ListingActionView(APIView):
    action = ""

    def post(self, request, pk):
        u = request.user
        if self.action == "buy":
            x = services.buy(u, pk, request.data.get("total"))
        elif self.action == "cancel":
            x = services.cancel_listing(u, pk)
        elif self.action == "confirm":
            x = services.confirm_received(u, pk)
        else:
            x = services.verify_transfer(u, pk)
        return Response(listing_data(x, u))


class WithdrawalsView(APIView):
    def get(self, request):
        return Response({"withdrawable": services.withdrawable(request.user), "min": store.get_int("min_withdrawal"),
                         "items": [withdrawal_data(w) for w in Withdrawal.objects.filter(user=request.user)[:30]]})

    def post(self, request):
        d = request.data
        w = services.request_withdrawal(request.user, d.get("amount"), d.get("card_number"), d.get("idempotency_key"))
        return Response(withdrawal_data(w), status=201)


class AdminMarketView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        deals = Listing.objects.filter(status__in=[S.AWAITING, S.ACTIVE]).select_related("seller", "buyer")[:200]
        pending = Withdrawal.objects.filter(status=Withdrawal.Status.PENDING).select_related("user")[:200]
        return Response({"listings": [listing_data(x, admin=True) for x in deals],
                         "withdrawals": [withdrawal_data(w, admin=True) for w in pending]})


class AdminListingActionView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, pk, action):
        if action == "complete":
            x = services.complete(pk, "admin tasdiqladi", actor=request.user)
        elif action == "refund":
            x = services.refund(request.user, pk)
        elif action == "cancel":
            x = services.cancel_listing(None, pk, admin=True)
        else:
            raise ServiceError("Unknown action", "not_found", 404)
        return Response(listing_data(x, admin=True))


class AdminWithdrawalActionView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, pk, action):
        if action not in ("paid", "reject"):
            raise ServiceError("Unknown action", "not_found", 404)
        return Response(withdrawal_data(services.process_withdrawal(request.user, pk, action == "paid"), admin=True))
