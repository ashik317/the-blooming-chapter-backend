"""All CRM (staff-only) endpoints live under /api/admin/."""
from django.urls import include, path

urlpatterns = [
    path("", include("apps.accounts.admin_urls")),
    path("", include("apps.books.admin_urls")),
    path("", include("apps.cafe.admin_urls")),
    path("", include("apps.flowers.admin_urls")),
    path("", include("apps.orders.admin_urls")),
    path("", include("apps.payments.admin_urls")),
    path("", include("apps.notifications.admin_urls")),
    path("", include("apps.chat.admin_urls")),
    path("", include("apps.dashboard.admin_urls")),
]
