from rest_framework import serializers

from .models import Conversation, Message


class MessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = ["id", "body", "is_from_staff", "sender_name", "is_read", "created_at"]
        read_only_fields = ["id", "is_from_staff", "sender_name", "is_read", "created_at"]

    def get_sender_name(self, obj):
        return "The Blooming Chapter team" if obj.is_from_staff else obj.sender.display_name


class ConversationSerializer(serializers.ModelSerializer):
    customer_email = serializers.EmailField(source="customer.email", read_only=True)
    customer_name = serializers.CharField(source="customer.display_name", read_only=True)
    unread = serializers.IntegerField(read_only=True, default=0)
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = ["id", "customer_email", "customer_name", "is_closed", "last_message_at", "unread", "last_message"]
        read_only_fields = ["id", "last_message_at"]

    def get_last_message(self, obj):
        m = obj.messages.order_by("-created_at").first()
        return m.body[:120] if m else ""
