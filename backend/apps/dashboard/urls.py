from django.urls import path

from . import admin_api as a
from . import emoji_files, theme, views

urlpatterns = [
    path("api/public/settings/", views.PublicSettingsView.as_view()),
    path("api/admin/settings/", views.SettingsView.as_view()),
    path("api/admin/stats/", a.StatsView.as_view()),
    path("api/admin/funds/", a.FundsView.as_view()),
    path("api/admin/users/", a.UserListView.as_view()),
    path("api/admin/users/<int:pk>/", a.UserDetailView.as_view()),
    path("api/admin/broadcast-targets/", a.BroadcastTargetsView.as_view()),
    path("api/admin/users/<int:pk>/block/", a.UserBlockView.as_view()),
    path("api/admin/users/<int:pk>/staff/", a.UserStaffView.as_view()),
    path("api/admin/users/<int:pk>/adjust/", a.UserAdjustView.as_view()),
    path("api/admin/suppliers/", a.SupplierListView.as_view()),
    path("api/admin/suppliers/<int:pk>/", a.SupplierDetailView.as_view()),
    path("api/admin/suppliers/<int:pk>/balance/", a.SupplierBalanceView.as_view()),
    path("api/admin/audit-log/", a.AuditLogView.as_view()),
    path("api/public/theme/", theme.PublicThemeView.as_view()),
    path("api/public/emoji/<str:emoji_id>/", emoji_files.EmojiFileView.as_view()),
    path("api/admin/theme/", theme.AdminThemeView.as_view()),
]
