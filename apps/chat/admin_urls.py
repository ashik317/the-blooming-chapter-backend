from django.urls import path

from . import views

urlpatterns = [
    path("conversations/", views.AdminConversationListView.as_view(), name="admin-conversations"),
    path("conversations/<int:pk>/", views.AdminConversationDetailView.as_view(), name="admin-conversation"),
    path("conversations/<int:pk>/messages/", views.AdminMessagesView.as_view(), name="admin-conversation-messages"),
]
