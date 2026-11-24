from django.db.models import Prefetch
from rest_framework import generics, permissions, status
from rest_framework.response import Response

from apps.core.permissions import IsStaff

from . import serializers as s
from .models import CartItem, Order
from .services import add_to_cart, create_order_from_cart, get_cart, on_status_changed

CART_ITEMS = Prefetch("items", queryset=CartItem.objects.select_related("book", "menu_item", "flower"))


def cart_response(request, code=status.HTTP_200_OK):
    cart = get_cart(request.user).__class__.objects.prefetch_related(CART_ITEMS).get(user=request.user)
    return Response(s.CartSerializer(cart, context={"request": request}).data, status=code)


class CartView(generics.RetrieveAPIView):
    serializer_class = s.CartSerializer
    permission_classes = [permissions.IsAuthenticated]

    def retrieve(self, request, *args, **kwargs):
        return cart_response(request)


class CartItemAddView(generics.CreateAPIView):
    serializer_class = s.AddToCartSerializer
    permission_classes = [permissions.IsAuthenticated]

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        add_to_cart(request.user, d["item_type"], d["product"], d["quantity"])
        return cart_response(request, status.HTTP_201_CREATED)


class CartItemDetailView(generics.UpdateAPIView, generics.DestroyAPIView):
    serializer_class = s.UpdateCartItemSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["patch", "delete"]

    def get_queryset(self):
        return CartItem.objects.filter(cart__user=self.request.user)

    def update(self, request, *args, **kwargs):
        super().update(request, *args, **kwargs)
        return cart_response(request)

    def destroy(self, request, *args, **kwargs):
        super().destroy(request, *args, **kwargs)
        return cart_response(request)


class CartClearView(generics.GenericAPIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request):
        get_cart(request.user).items.all().delete()
        return cart_response(request)


class CheckoutView(generics.CreateAPIView):
    """Turns the cart into an order (status pending). Next step: POST to a payment init endpoint."""

    serializer_class = s.CheckoutSerializer
    permission_classes = [permissions.IsAuthenticated]

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        order = create_order_from_cart(request.user, ser.validated_data)
        return Response(s.OrderSerializer(order, context={"request": request}).data, status=status.HTTP_201_CREATED)


class MyOrderListView(generics.ListAPIView):
    serializer_class = s.OrderSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ["status", "payment_status"]

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).prefetch_related("items__book", "items__menu_item", "items__flower")


class MyOrderDetailView(generics.RetrieveAPIView):
    serializer_class = s.OrderSerializer
    permission_classes = [permissions.IsAuthenticated]
    lookup_field = "order_number"

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user)


class MyOrderCancelView(generics.GenericAPIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, order_number):
        order = generics.get_object_or_404(Order, user=request.user, order_number=order_number)
        if not order.is_payable:
            return Response({"detail": "Only unpaid orders can be cancelled."}, status=400)
        old = order.status
        order.status = Order.Status.CANCELLED
        order.save(update_fields=["status", "updated_at"])
        on_status_changed(order, old)
        return Response(s.OrderSerializer(order, context={"request": request}).data)


# ---- CRM ---------------------------------------------------------------------
class AdminOrderListView(generics.ListAPIView):
    serializer_class = s.AdminOrderSerializer
    permission_classes = [IsStaff]
    queryset = Order.objects.select_related("user").prefetch_related("items")
    filterset_fields = ["status", "payment_status", "fulfillment", "payment_method"]
    search_fields = ["order_number", "user__email", "contact_name", "contact_phone"]
    ordering_fields = ["created_at", "total"]


class AdminOrderDetailView(generics.RetrieveUpdateAPIView):
    """PATCH {"status": "shipped"}; the customer is notified + emailed."""

    serializer_class = s.AdminOrderSerializer
    permission_classes = [IsStaff]
    queryset = Order.objects.select_related("user").prefetch_related("items")

    def perform_update(self, serializer):
        old = serializer.instance.status
        order = serializer.save()
        on_status_changed(order, old)
