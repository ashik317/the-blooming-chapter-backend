from django.urls import path

from . import views

urlpatterns = [path("messages/", views.MyMessagesView.as_view(), name="my-messages")]
