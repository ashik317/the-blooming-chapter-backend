from django.urls import path

from . import views

urlpatterns = [path("notifications/broadcast/", views.BroadcastView.as_view(), name="admin-broadcast")]
