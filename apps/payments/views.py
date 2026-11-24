"""
Payment flow (both gateways):
1. Frontend: POST /api/orders/checkout/           -> order (pending)
2. Frontend: POST /api/payments/<gateway>/init/   -> {redirect_url}
3. Customer pays on the gateway page.
4. Gateway calls our callback (+ IPN for SSLCommerz). We validate server-to-server,
   mark the order paid, then redirect the browser to FRONTEND_URL/payment/<result>.
"""
import logging
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsStaff
from apps.orders.models import Order
from apps.orders.services import mark_order_paid, mark_order_payment_failed

from . import bkash, sslcommerz
from .models import Payment
from .serializers import PaymentInitSerializer, PaymentSerializer

log = logging.getLogger(__name__)


def front(result, order_number="", reason=""):
    url = f"{settings.FRONTEND_URL}/payment/{result}?order={order_number}"
    return redirect(f"{url}&reason={reason}" if reason else url)


class _InitBase(generics.GenericAPIView):
    serializer_class = PaymentInitSerializer
    permission_classes = [permissions.IsAuthenticated]
    provider = None

    def get_order(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        order = get_object_or_404(Order, order_number=ser.validated_data["order_number"], user=request.user)
        if not order.is_payable:
            return None
        return order


class SSLCommerzInitView(_InitBase):
    def post(self, request):
        order = self.get_order(request)
        if not order:
            return Response({"detail": "This order can't be paid."}, status=400)
        payment = Payment.objects.create(order=order, provider=Payment.Provider.SSLCOMMERZ, amount=order.total)
        try:
            body = sslcommerz.init_session(payment)
        except (sslcommerz.SSLCommerzError, ValueError, Exception) as exc:  # noqa: BLE001 - surface gateway errors
            log.warning("SSLCommerz init failed: %s", exc)
            payment.status = Payment.Status.FAILED
            payment.raw_response = {"error": str(exc)}
            payment.save()
            return Response({"detail": str(exc)}, status=502)
        payment.gateway_ref = body.get("sessionkey", "")
        payment.raw_response = {"init": body}
        payment.save()
        return Response({"redirect_url": body["GatewayPageURL"], "tran_id": payment.tran_id})


class _SSLCallbackBase(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def handle_valid(self, data):
        tran_id, val_id = data.get("tran_id"), data.get("val_id")
        payment = Payment.objects.filter(tran_id=tran_id, provider=Payment.Provider.SSLCOMMERZ).select_related("order").first()
        if not payment or not val_id:
            return None, False
        ok, body = sslcommerz.validate(val_id, payment.tran_id, payment.amount)
        with transaction.atomic():
            payment.raw_response = {**payment.raw_response, "validation": body}
            payment.gateway_ref = val_id
            payment.gateway_trx_id = body.get("bank_tran_id", "")
            payment.status = Payment.Status.SUCCESS if ok else Payment.Status.FAILED
            payment.save()
            if ok:
                mark_order_paid(payment.order_id, f"sslcommerz/{body.get('card_type', '')}".rstrip("/"), payment.gateway_trx_id)
        return payment, ok


class SSLCommerzSuccessView(_SSLCallbackBase):
    def post(self, request):
        try:
            payment, ok = self.handle_valid(request.data)
        except Exception:  # noqa: BLE001
            log.exception("SSLCommerz validation error")
            return front("failed", reason="validation_error")
        if not payment:
            return front("failed", reason="unknown_transaction")
        if not ok:
            mark_order_payment_failed(payment.order)
            return front("failed", payment.order.order_number, "not_valid")
        return front("success", payment.order.order_number)


class SSLCommerzFailView(_SSLCallbackBase):
    result = "failed"
    status_value = Payment.Status.FAILED

    def post(self, request):
        payment = Payment.objects.filter(tran_id=request.data.get("tran_id")).select_related("order").first()
        if not payment:
            return front(self.result)
        if payment.status == Payment.Status.INITIATED:
            payment.status = self.status_value
            payment.raw_response = {**payment.raw_response, "callback": dict(request.data.items())}
            payment.save()
            mark_order_payment_failed(payment.order)
        return front(self.result, payment.order.order_number)


class SSLCommerzCancelView(SSLCommerzFailView):
    result = "cancelled"
    status_value = Payment.Status.CANCELLED


class SSLCommerzIPNView(_SSLCallbackBase):
    """Server-to-server notification. Makes sure the order is paid even if the customer closed the browser."""

    def post(self, request):
        if request.data.get("status") not in ("VALID", "VALIDATED"):
            return Response({"received": True})
        try:
            _, ok = self.handle_valid(request.data)
        except Exception:  # noqa: BLE001
            log.exception("SSLCommerz IPN error")
            return Response({"received": False}, status=500)
        return Response({"received": True, "valid": ok})


class BkashCreateView(_InitBase):
    def post(self, request):
        order = self.get_order(request)
        if not order:
            return Response({"detail": "This order can't be paid."}, status=400)
        payment = Payment.objects.create(order=order, provider=Payment.Provider.BKASH, amount=order.total)
        try:
            body = bkash.create_payment(payment)
        except Exception as exc:  # noqa: BLE001
            log.warning("bKash create failed: %s", exc)
            payment.status = Payment.Status.FAILED
            payment.raw_response = {"error": str(exc)}
            payment.save()
            return Response({"detail": str(exc)}, status=502)
        payment.gateway_ref = body["paymentID"]
        payment.raw_response = {"create": body}
        payment.save()
        return Response({"redirect_url": body["bkashURL"], "tran_id": payment.tran_id})


class BkashCallbackView(APIView):
    """bKash redirects the customer here: ?paymentID=...&status=success|failure|cancel"""

    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        payment_id = request.query_params.get("paymentID", "")
        result = request.query_params.get("status", "")
        payment = Payment.objects.filter(gateway_ref=payment_id, provider=Payment.Provider.BKASH).select_related("order").first()
        if not payment:
            return front("failed", reason="unknown_transaction")
        order_no = payment.order.order_number
        if payment.status == Payment.Status.SUCCESS:
            return front("success", order_no)
        if result != "success":
            payment.status = Payment.Status.CANCELLED if result == "cancel" else Payment.Status.FAILED
            payment.save()
            mark_order_payment_failed(payment.order)
            return front("cancelled" if result == "cancel" else "failed", order_no)
        try:
            body = bkash.execute_payment(payment_id)
            if body.get("transactionStatus") != "Completed":
                body = bkash.query_payment(payment_id)  # execute may time out but still succeed
        except Exception:  # noqa: BLE001
            log.exception("bKash execute error")
            return front("failed", order_no, "execute_error")
        try:
            amount_ok = Decimal(str(body.get("amount", "0"))) == payment.amount
        except InvalidOperation:
            amount_ok = False
        ok = body.get("transactionStatus") == "Completed" and amount_ok
        with transaction.atomic():
            payment.raw_response = {**payment.raw_response, "execute": body}
            payment.gateway_trx_id = body.get("trxID", "")
            payment.status = Payment.Status.SUCCESS if ok else Payment.Status.FAILED
            payment.save()
            if ok:
                mark_order_paid(payment.order_id, "bkash", payment.gateway_trx_id)
        if not ok:
            mark_order_payment_failed(payment.order)
            return front("failed", order_no, body.get("statusMessage", "not_completed"))
        return front("success", order_no)


class MyPaymentListView(generics.ListAPIView):
    serializer_class = PaymentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Payment.objects.filter(order__user=self.request.user).select_related("order__user")


class AdminPaymentListView(generics.ListAPIView):
    serializer_class = PaymentSerializer
    permission_classes = [IsStaff]
    queryset = Payment.objects.select_related("order__user")
    filterset_fields = ["provider", "status"]
    search_fields = ["tran_id", "gateway_trx_id", "order__order_number", "order__user__email"]
