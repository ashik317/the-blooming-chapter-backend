from rest_framework import serializers

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "kind", "title", "message", "link", "is_read", "created_at"]
        read_only_fields = ["id", "kind", "title", "message", "link", "created_at"]


class BroadcastSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    message = serializers.CharField()
    link = serializers.CharField(required=False, allow_blank=True, default="")
    send_email = serializers.BooleanField(default=False)
    kind = serializers.ChoiceField(choices=Notification.Kind.choices, default=Notification.Kind.PROMO)
