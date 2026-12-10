from django.urls import path

from .views import LeaderboardView

urlpatterns = [path("api/leaderboard/", LeaderboardView.as_view())]
