"""Business rules for carts and orders. Views stay thin; everything important happens here."""
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.books.models import Book, DigitalPurchase
from apps.flowers.models import Flower
from apps.notifications.models import Notification
from apps.notifications.services import notify, notify_staff

from .models import Cart, ItemType, Order, OrderItem


def get_cart(user):
    cart, _ = Cart.objects.get_or_create(user=user)
    return cart


def validate_line(user, item_type, product, quantity):
    """Raise ValidationError if this product can't be bought in this quantity."""
    if item_type == ItemType.BOOK_PHYSICAL:
        if not product.is_active or not product.sells_physical:
            raise ValidationError("This printed book is not for sale.")
        if product.stock < quantity:
            raise ValidationError(f"Only {product.stock} printed copies of “{product.title}” left.")
    elif item_type == ItemType.BOOK_DIGITAL:
        if not product.is_active or not product.sells_download:
            raise ValidationError("This book's PDF is not for sale.")
        if product.user_owns_download(user):
            raise ValidationError(f"You already own the PDF of “{product.title}”.")
    elif item_type == ItemType.MENU:
        if not product.is_available:
            raise ValidationError(f"“{product.name}” is not available right now.")
    elif item_type == ItemType.FLOWER:
        if not product.is_available:
            raise ValidationError(f"“{product.name}” is not available right now.")
        if product.stock < quantity:
            raise ValidationError(f"Only {product.stock} of “{product.name}” left.")


def add_to_cart(user, item_type, product, quantity):
    cart = get_cart(user)
    field = {ItemType.BOOK_PHYSICAL: "book", ItemType.BOOK_DIGITAL: "book", ItemType.MENU: "menu_item", ItemType.FLOWER: "flower"}[item_type]
    item = cart.items.filter(item_type=item_type, **{field: product}).first()
    if item_type == ItemType.BOOK_DIGITAL:
        quantity = 1
        if item:
            return item
    new_qty = (item.quantity if item else 0) + quantity
    validate_line(user, item_type, product, new_qty)
    if item:
        item.quantity = new_qty
        item.save(update_fields=["quantity", "updated_at"])
        return item
    return cart.items.create(item_type=item_type, quantity=quantity, **{field: product})


@transaction.atomic
def create_order_from_cart(user, data):
    cart = get_cart(user)
    items = list(cart.items.select_related("book", "menu_item", "flower"))
    if not items:
        raise ValidationError("Your cart is empty.")
    for it in items:
        validate_line(user, it.item_type, it.product, it.quantity)

    only_digital = all(i.item_type == ItemType.BOOK_DIGITAL for i in items)
    needs_shipping = any(i.needs_shipping for i in items)
    fulfillment = Order.Fulfillment.DIGITAL if only_digital else data.get("fulfillment", Order.Fulfillment.PICKUP)
    if fulfillment == Order.Fulfillment.DIGITAL and not only_digital:
        raise ValidationError({"fulfillment": "Choose delivery, pickup or dine-in for physical items."})
    if fulfillment == Order.Fulfillment.DELIVERY and not data.get("address"):
        raise ValidationError({"address": "Delivery address is required."})

    subtotal = sum((i.current_price * i.quantity for i in items), Decimal("0"))
    delivery_fee = Decimal(settings.DELIVERY_FEE) if fulfillment == Order.Fulfillment.DELIVERY and needs_shipping else Decimal("0")
    order = Order.objects.create(
        user=user,
        fulfillment=fulfillment,
        contact_name=data.get("contact_name") or user.full_name or user.email,
        contact_phone=data.get("contact_phone") or user.phone,
        contact_email=user.email,
        address=data.get("address", ""),
        city=data.get("city", ""),
        note=data.get("note", ""),
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total=subtotal + delivery_fee,
    )
    OrderItem.objects.bulk_create(
        [
            OrderItem(
                order=order, item_type=i.item_type, book=i.book, menu_item=i.menu_item, flower=i.flower,
                quantity=i.quantity, name=i.product_name, unit_price=i.current_price,
                line_total=i.current_price * i.quantity,
            )
            for i in items
        ]
    )
    cart.items.all().delete()
    notify(user, f"Order {order.order_number} placed", f"Total ৳{order.total}. Complete the payment to confirm.",
           kind=Notification.Kind.ORDER, link=f"/dashboard/orders/{order.order_number}")
    return order


@transaction.atomic
def mark_order_paid(order_id, method, transaction_ref=""):
    """Idempotent: safe to call from both the browser redirect and the gateway IPN."""
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.payment_status == Order.PaymentStatus.PAID:
        return order, False

    for item in order.items.select_related("book", "flower"):
        if item.item_type == ItemType.BOOK_PHYSICAL:
            Book.objects.filter(pk=item.book_id, stock__gte=item.quantity).update(stock=F("stock") - item.quantity)
        elif item.item_type == ItemType.FLOWER:
            Flower.objects.filter(pk=item.flower_id, stock__gte=item.quantity).update(stock=F("stock") - item.quantity)
        elif item.item_type == ItemType.BOOK_DIGITAL:
            DigitalPurchase.objects.get_or_create(user=order.user, book=item.book, defaults={"order": order})

    order.payment_status = Order.PaymentStatus.PAID
    order.payment_method = method
    order.paid_at = timezone.now()
    order.status = Order.Status.COMPLETED if order.fulfillment == Order.Fulfillment.DIGITAL else Order.Status.PAID
    order.save()

    lines = "\n".join(f"{i.quantity} × {i.name} — ৳{i.line_total}" for i in order.items.all())
    digital = "\nYour PDF books are now in My Library, ready to read and download." if order.items.filter(
        item_type=ItemType.BOOK_DIGITAL).exists() else ""
    notify(
        order.user, f"Payment received for {order.order_number}",
        f"Thank you! We received ৳{order.total} via {method}. Transaction: {transaction_ref}\n{lines}{digital}",
        kind=Notification.Kind.PAYMENT, link=f"/dashboard/orders/{order.order_number}", email=True,
    )
    notify_staff(f"New paid order {order.order_number}", f"৳{order.total} via {method} — {order.get_fulfillment_display()}",
                 kind=Notification.Kind.ORDER, link=f"/crm/orders/{order.pk}")
    return order, True


def mark_order_payment_failed(order):
    if order.payment_status != Order.PaymentStatus.PAID:
        order.payment_status = Order.PaymentStatus.FAILED
        order.save(update_fields=["payment_status", "updated_at"])
        notify(order.user, f"Payment failed for {order.order_number}", "You can try paying again from your orders.",
               kind=Notification.Kind.PAYMENT, link=f"/dashboard/orders/{order.order_number}")


STATUS_MESSAGES = {
    Order.Status.PROCESSING: "We're preparing your order.",
    Order.Status.READY: "Your order is ready for pickup at the shop.",
    Order.Status.SHIPPED: "Your order is on the way.",
    Order.Status.DELIVERED: "Your order was delivered. Enjoy!",
    Order.Status.COMPLETED: "Your order is complete. Thank you!",
    Order.Status.CANCELLED: "Your order was cancelled.",
}


def on_status_changed(order, old_status):
    if order.status != old_status and order.status in STATUS_MESSAGES:
        notify(order.user, f"Order {order.order_number}: {order.get_status_display()}", STATUS_MESSAGES[order.status],
               kind=Notification.Kind.ORDER, link=f"/dashboard/orders/{order.order_number}", email=True)
