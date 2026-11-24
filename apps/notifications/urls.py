from django.urls import path

from . import views

urlpatterns = [
    path("", views.NotificationListView.as_view(), name="notifications"),
    path("unread-count/", views.UnreadCountView.as_view(), name="notifications-unread"),
    path("mark-all-read/", views.MarkAllReadView.as_view(), name="notifications-mark-all"),
    path("<int:pk>/", views.NotificationDetailView.as_view(), name="notification-detail"),
]
