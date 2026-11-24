"""Customer ↔ shop chat over REST. The frontend polls every few seconds (simple and reliable).
Upgrade path: Django Channels + Redis for WebSockets, using the same models."""
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions

from apps.core.permissions import IsStaff
from apps.notifications.models import Notification
from apps.notifications.services import notify, notify_staff

from .models import Conversation, Message
from .serializers import ConversationSerializer, MessageSerializer


class MyMessagesView(generics.ListCreateAPIView):
    """GET: my thread with the shop (marks staff replies as read). POST {"body": "..."}"""

    serializer_class = MessageSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None

    def get_conversation(self):
        conv, _ = Conversation.objects.get_or_create(customer=self.request.user)
        return conv

    def get_queryset(self):
        conv = self.get_conversation()
        conv.messages.filter(is_from_staff=True, is_read=False).update(is_read=True)
        return conv.messages.select_related("sender")

    def perform_create(self, serializer):
        conv = self.get_conversation()
        msg = serializer.save(conversation=conv, sender=self.request.user, is_from_staff=False)
        conv.last_message_at = msg.created_at
        conv.is_closed = False
        conv.save(update_fields=["last_message_at", "is_closed", "updated_at"])
        notify_staff(f"New message from {self.request.user.display_name}", msg.body[:140],
                     kind=Notification.Kind.MESSAGE, link=f"/crm/messages?c={conv.pk}")


class AdminConversationListView(generics.ListAPIView):
    serializer_class = ConversationSerializer
    permission_classes = [IsStaff]
    search_fields = ["customer__email", "customer__full_name"]
    filterset_fields = ["is_closed"]

    def get_queryset(self):
        return Conversation.objects.select_related("customer").annotate(
            unread=Count("messages", filter=Q(messages__is_from_staff=False, messages__is_read=False))
        )


class AdminConversationDetailView(generics.RetrieveUpdateAPIView):
    """PATCH {"is_closed": true} to close a thread."""

    serializer_class = ConversationSerializer
    permission_classes = [IsStaff]
    queryset = Conversation.objects.select_related("customer")


class AdminMessagesView(generics.ListCreateAPIView):
    serializer_class = MessageSerializer
    permission_classes = [IsStaff]
    pagination_class = None

    def get_conversation(self):
        return get_object_or_404(Conversation, pk=self.kwargs["pk"])

    def get_queryset(self):
        conv = self.get_conversation()
        conv.messages.filter(is_from_staff=False, is_read=False).update(is_read=True)
        return conv.messages.select_related("sender")

    def perform_create(self, serializer):
        conv = self.get_conversation()
        msg = serializer.save(conversation=conv, sender=self.request.user, is_from_staff=True)
        conv.last_message_at = timezone.now()
        conv.save(update_fields=["last_message_at", "updated_at"])
        notify(conv.customer, "New reply from The Blooming Chapter", msg.body[:140], kind=Notification.Kind.MESSAGE,
               link="/dashboard/messages", email=True)
