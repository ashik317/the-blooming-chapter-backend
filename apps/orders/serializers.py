from rest_framework import serializers

from apps.books.models import Book
from apps.cafe.models import MenuItem
from apps.flowers.models import Flower

from .models import Cart, CartItem, ItemType, Order, OrderItem

PRODUCT_MODELS = {
    ItemType.BOOK_PHYSICAL: Book,
    ItemType.BOOK_DIGITAL: Book,
    ItemType.MENU: MenuItem,
    ItemType.FLOWER: Flower,
}


class LineMixin(serializers.Serializer):
    product_id = serializers.SerializerMethodField()
    product_slug = serializers.SerializerMethodField()
    image = serializers.SerializerMethodField()

    def get_product_id(self, obj):
        return obj.product.pk if obj.product else None

    def get_product_slug(self, obj):
        return getattr(obj.product, "slug", None)

    def get_image(self, obj):
        f = obj.image
        if not f:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(f.url) if request else f.url


class CartItemSerializer(LineMixin, serializers.ModelSerializer):
    name = serializers.CharField(source="product_name", read_only=True)
    unit_price = serializers.DecimalField(source="current_price", max_digits=10, decimal_places=2, read_only=True)
    line_total = serializers.SerializerMethodField()

    class Meta:
        model = CartItem
        fields = ["id", "item_type", "product_id", "product_slug", "name", "image", "unit_price", "quantity", "line_total"]
        read_only_fields = ["item_type"]

    def get_line_total(self, obj):
        return f"{obj.current_price * obj.quantity:.2f}"


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    item_count = serializers.SerializerMethodField()
    only_digital = serializers.SerializerMethodField()
    needs_shipping = serializers.SerializerMethodField()

    class Meta:
        model = Cart
        fields = ["id", "items", "subtotal", "item_count", "only_digital", "needs_shipping"]

    def get_item_count(self, obj):
        return sum(i.quantity for i in obj.items.all())

    def get_only_digital(self, obj):
        items = obj.items.all()
        return bool(items) and all(i.item_type == ItemType.BOOK_DIGITAL for i in items)

    def get_needs_shipping(self, obj):
        return any(i.needs_shipping for i in obj.items.all())


class AddToCartSerializer(serializers.Serializer):
    item_type = serializers.ChoiceField(choices=ItemType.choices)
    product_id = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1, max_value=50, default=1)

    def validate(self, attrs):
        model = PRODUCT_MODELS[attrs["item_type"]]
        try:
            attrs["product"] = model.objects.get(pk=attrs["product_id"])
        except model.DoesNotExist:
            raise serializers.ValidationError({"product_id": "Product not found."})
        return attrs


class UpdateCartItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = CartItem
        fields = ["quantity"]

    def validate_quantity(self, value):
        from .services import validate_line

        item = self.instance
        if item.item_type == ItemType.BOOK_DIGITAL and value != 1:
            raise serializers.ValidationError("A PDF download can only be bought once.")
        if value < 1:
            raise serializers.ValidationError("Quantity must be at least 1.")
        validate_line(item.cart.user, item.item_type, item.product, value)
        return value


class CheckoutSerializer(serializers.Serializer):
    fulfillment = serializers.ChoiceField(choices=Order.Fulfillment.choices, default=Order.Fulfillment.PICKUP)
    contact_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    contact_phone = serializers.CharField(max_length=20)
    address = serializers.CharField(required=False, allow_blank=True, default="")
    city = serializers.CharField(required=False, allow_blank=True, default="")
    note = serializers.CharField(required=False, allow_blank=True, default="")


class OrderItemSerializer(LineMixin, serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = ["id", "item_type", "product_id", "product_slug", "name", "image", "unit_price", "quantity", "line_total"]


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    fulfillment_display = serializers.CharField(source="get_fulfillment_display", read_only=True)
    is_payable = serializers.BooleanField(read_only=True)

    class Meta:
        model = Order
        fields = [
            "id", "order_number", "status", "status_display", "payment_status", "payment_method", "fulfillment",
            "fulfillment_display", "contact_name", "contact_phone", "contact_email", "address", "city", "note",
            "subtotal", "delivery_fee", "total", "is_payable", "paid_at", "created_at", "items",
        ]


class AdminOrderSerializer(OrderSerializer):
    customer_email = serializers.EmailField(source="user.email", read_only=True)

    class Meta(OrderSerializer.Meta):
        fields = OrderSerializer.Meta.fields + ["customer_email"]
        read_only_fields = [f for f in OrderSerializer.Meta.fields if f not in ("status", "payment_status", "note")]
