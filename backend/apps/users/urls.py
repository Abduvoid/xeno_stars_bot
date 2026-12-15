from django.urls import path
from . import views

urlpatterns = [
    path("api/auth/telegram/", views.TelegramAuthView.as_view()),
    path("api/bot/auth/", views.BotAuthView.as_view()),
    path("api/recipients/resolve/", views.ResolveRecipientView.as_view()),
    path("api/user/profile/", views.ProfileView.as_view()),
    path("api/user/referrals/", views.ReferralView.as_view()),
    path("api/public/avatar-lookup/", views.AvatarLookupView.as_view()),
    path("api/public/avatar/<str:username>/", views.AvatarView.as_view()),
]
