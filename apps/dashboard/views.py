from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework import generics, permissions
from rest_framework.response import Response

from apps.books.models import Book, DigitalPurchase, ReadingProgress, SavedBook
from apps.books.serializers import ReadingProgressSerializer
from apps.chat.models import Message
from apps.core.permissions import IsStaff
from apps.flowers.models import Flower
from apps.notifications.models import Notification
from apps.orders.models import ItemType, Order, OrderItem
from apps.orders.serializers import AdminOrderSerializer, OrderSerializer


class UserDashboardView(generics.GenericAPIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        u = request.user
        orders = Order.objects.filter(user=u)
        paid = orders.filter(payment_status=Order.PaymentStatus.PAID)
        ctx = {"request": request}
        return Response({
            "stats": {
                "orders": orders.count(),
                "active_orders": orders.exclude(status__in=["completed", "delivered", "cancelled"]).count(),
                "total_spent": paid.aggregate(t=Sum("total"))["t"] or 0,
                "books_owned": DigitalPurchase.objects.filter(user=u).count(),
                "saved_books": SavedBook.objects.filter(user=u).count(),
                "unread_notifications": Notification.objects.filter(user=u, is_read=False).count(),
                "unread_messages": Message.objects.filter(conversation__customer=u, is_from_staff=True, is_read=False).count(),
            },
            "continue_reading": ReadingProgressSerializer(
                ReadingProgress.objects.filter(user=u).select_related("book__author")[:4], many=True, context=ctx
            ).data,
            "recent_orders": OrderSerializer(orders.prefetch_related("items")[:5], many=True, context=ctx).data,
        })


class AdminDashboardView(generics.GenericAPIView):
    permission_classes = [IsStaff]

    def get(self, request):
        now = timezone.now()
        today = now.date()
        paid = Order.objects.filter(payment_status=Order.PaymentStatus.PAID)
        week_ago = now - timedelta(days=6)
        daily = {
            r["day"]: r["revenue"]
            for r in paid.filter(paid_at__date__gte=week_ago.date())
            .annotate(day=TruncDate("paid_at")).values("day").annotate(revenue=Sum("total"))
        }
        revenue_7d = [
            {"date": (today - timedelta(days=i)).isoformat(), "revenue": daily.get(today - timedelta(days=i), 0)}
            for i in range(6, -1, -1)
        ]
        by_type = {
            r["item_type"]: r["revenue"]
            for r in OrderItem.objects.filter(order__payment_status="paid").values("item_type").annotate(revenue=Sum("line_total"))
        }
        return Response({
            "stats": {
                "revenue_total": paid.aggregate(t=Sum("total"))["t"] or 0,
                "revenue_today": paid.filter(paid_at__date=today).aggregate(t=Sum("total"))["t"] or 0,
                "orders_today": Order.objects.filter(created_at__date=today).count(),
                "orders_to_fulfil": paid.filter(status__in=["paid", "processing", "ready", "shipped"]).count(),
                "customers": get_user_model().objects.filter(is_staff=False).count(),
                "books": Book.objects.filter(is_active=True).count(),
                "unread_messages": Message.objects.filter(is_from_staff=False, is_read=False).count(),
            },
            "revenue_7d": revenue_7d,
            "revenue_by_type": [{"type": label, "revenue": by_type.get(value, 0)} for value, label in ItemType.choices],
            "orders_by_status": list(Order.objects.values("status").annotate(count=Count("id")).order_by("status")),
            "low_stock": {
                "books": list(Book.objects.filter(physical_price__isnull=False, stock__lte=3, is_active=True).values("id", "title", "stock")[:10]),
                "flowers": list(Flower.objects.filter(stock__lte=5, is_available=True).values("id", "name", "stock")[:10]),
            },
            "recent_orders": AdminOrderSerializer(
                Order.objects.select_related("user").prefetch_related("items")[:8], many=True, context={"request": request}
            ).data,
        })
