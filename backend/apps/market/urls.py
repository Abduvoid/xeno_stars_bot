from django.urls import path

from . import nfts
from . import views as v

urlpatterns = [
    path("api/market/my-nfts/", v.MyNftsView.as_view()),
    path("api/market/listings/", v.ListingsView.as_view()),
    path("api/market/deals/", v.DealsView.as_view()),
    *[path(f"api/market/listings/<uuid:pk>/{a}/", v.ListingActionView.as_view(action=a))
      for a in ("buy", "cancel", "confirm", "verify")],
    path("api/market/withdrawals/", v.WithdrawalsView.as_view()),
    path("api/public/nft/<str:name>/image/", nfts.NftImageView.as_view()),
    path("api/admin/market/", v.AdminMarketView.as_view()),
    path("api/admin/market/listings/<uuid:pk>/<str:action>/", v.AdminListingActionView.as_view()),
    path("api/admin/market/withdrawals/<uuid:pk>/<str:action>/", v.AdminWithdrawalActionView.as_view()),
]
