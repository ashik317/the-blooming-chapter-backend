from rest_framework import serializers

from .models import Payment


class PaymentInitSerializer(serializers.Serializer):
    order_number = serializers.CharField()


class PaymentSerializer(serializers.ModelSerializer):
    order_number = serializers.CharField(source="order.order_number", read_only=True)
    customer_email = serializers.EmailField(source="order.user.email", read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id", "order_number", "customer_email", "provider", "tran_id", "gateway_ref", "gateway_trx_id",
            "amount", "currency", "status", "created_at",
        ]
