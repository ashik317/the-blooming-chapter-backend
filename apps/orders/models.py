import secrets
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel


class ItemType(models.TextChoices):
    BOOK_PHYSICAL = "book_physical", "Printed book"
    BOOK_DIGITAL = "book_digital", "Book PDF download"
    MENU = "menu", "Coffee / tea / food"
    FLOWER = "flower", "Flowers"


class ProductRefMixin(models.Model):
    """One row = one product of any kind. Exactly one of book / menu_item / flower is set."""

    item_type = models.CharField(max_length=20, choices=ItemType.choices)
    book = models.ForeignKey("books.Book", on_delete=models.PROTECT, null=True, blank=True)
    menu_item = models.ForeignKey("cafe.MenuItem", on_delete=models.PROTECT, null=True, blank=True)
    flower = models.ForeignKey("flowers.Flower", on_delete=models.PROTECT, null=True, blank=True)
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        abstract = True

    @property
    def product(self):
        return self.book or self.menu_item or self.flower

    @property
    def product_name(self):
        if self.item_type == ItemType.BOOK_DIGITAL:
            return f"{self.book.title} (PDF)"
        return str(self.product)

    @property
    def current_price(self):
        if self.item_type == ItemType.BOOK_PHYSICAL:
            return self.book.physical_price or Decimal("0")
        if self.item_type == ItemType.BOOK_DIGITAL:
            return self.book.download_price or Decimal("0")
        return self.product.price

    @property
    def image(self):
        p = self.product
        f = getattr(p, "cover", None) or getattr(p, "image", None)
        return f if f else None

    @property
    def needs_shipping(self):
        return self.item_type in (ItemType.BOOK_PHYSICAL, ItemType.FLOWER)


class Cart(TimeStampedModel):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cart")

    @property
    def subtotal(self):
        return sum((i.current_price * i.quantity for i in self.items.all()), Decimal("0"))


class CartItem(ProductRefMixin, TimeStampedModel):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")

    class Meta:
        ordering = ["created_at"]


class Order(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting payment"
        PAID = "paid", "Paid"
        PROCESSING = "processing", "Processing"
        READY = "ready", "Ready for pickup"
        SHIPPED = "shipped", "Out for delivery"
        DELIVERED = "delivered", "Delivered"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Refunded"

    class Fulfillment(models.TextChoices):
        DELIVERY = "delivery", "Home delivery"
        PICKUP = "pickup", "Pick up at shop"
        DINE_IN = "dine_in", "Dine in"
        DIGITAL = "digital", "Digital only"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    order_number = models.CharField(max_length=30, unique=True, editable=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    payment_status = models.CharField(max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID)
    payment_method = models.CharField(max_length=20, blank=True)
    fulfillment = models.CharField(max_length=20, choices=Fulfillment.choices, default=Fulfillment.PICKUP)
    contact_name = models.CharField(max_length=150)
    contact_phone = models.CharField(max_length=20)
    contact_email = models.EmailField()
    address = models.TextField(blank=True)
    city = models.CharField(max_length=80, blank=True)
    note = models.TextField(blank=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "payment_status"])]

    def __str__(self):
        return self.order_number

    def save(self, *args, **kwargs):
        if not self.order_number:
            self.order_number = f"TBC{timezone.now():%y%m%d}-{secrets.token_hex(3).upper()}"
        super().save(*args, **kwargs)

    @property
    def is_payable(self):
        return self.payment_status in (self.PaymentStatus.UNPAID, self.PaymentStatus.FAILED) and self.status == self.Status.PENDING


class OrderItem(ProductRefMixin):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    name = models.CharField(max_length=255)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    def __str__(self):
        return f"{self.quantity} × {self.name}"
