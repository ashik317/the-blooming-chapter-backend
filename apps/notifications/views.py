from django.contrib.auth import get_user_model
from rest_framework import generics, permissions, status
from rest_framework.response import Response

from apps.core.permissions import IsStaff

from .models import Notification
from .serializers import BroadcastSerializer, NotificationSerializer
from .services import notify


class NotificationListView(generics.ListAPIView):
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ["is_read", "kind"]

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)


class NotificationDetailView(generics.RetrieveUpdateDestroyAPIView):
    """PATCH {"is_read": true} to mark one as read."""

    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)


class UnreadCountView(generics.GenericAPIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response({"unread": Notification.objects.filter(user=request.user, is_read=False).count()})


class MarkAllReadView(generics.GenericAPIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        updated = Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return Response({"updated": updated})


class BroadcastView(generics.GenericAPIView):
    """CRM: send a notification (and optional email) to every active customer."""

    serializer_class = BroadcastSerializer
    permission_classes = [IsStaff]

    def post(self, request):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        users = get_user_model().objects.filter(is_active=True, is_staff=False)
        for u in users:
            notify(u, d["title"], d["message"], kind=d["kind"], link=d["link"], email=d["send_email"])
        return Response({"sent_to": users.count()}, status=status.HTTP_201_CREATED)
