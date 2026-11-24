"""SSLCommerz v4 integration. Docs: https://developer.sslcommerz.com/doc/v4/"""
from decimal import Decimal

import requests
from django.conf import settings


class SSLCommerzError(Exception):
    pass


def _base():
    return "https://sandbox.sslcommerz.com" if settings.SSLCOMMERZ["SANDBOX"] else "https://securepay.sslcommerz.com"


def _creds():
    cfg = settings.SSLCOMMERZ
    if not cfg["STORE_ID"] or not cfg["STORE_PASSWORD"]:
        raise SSLCommerzError("SSLCommerz is not configured (SSLCOMMERZ_STORE_ID / SSLCOMMERZ_STORE_PASSWORD).")
    return cfg["STORE_ID"], cfg["STORE_PASSWORD"]


def init_session(payment):
    """Create a payment session; returns the hosted GatewayPageURL to redirect the customer to."""
    store_id, store_pass = _creds()
    order = payment.order
    cb = f"{settings.BACKEND_URL}/api/payments/sslcommerz"
    names = ", ".join(i.name for i in order.items.all())[:250]
    data = {
        "store_id": store_id,
        "store_passwd": store_pass,
        "total_amount": str(payment.amount),
        "currency": payment.currency,
        "tran_id": payment.tran_id,
        "success_url": f"{cb}/success/",
        "fail_url": f"{cb}/fail/",
        "cancel_url": f"{cb}/cancel/",
        "ipn_url": f"{cb}/ipn/",
        "cus_name": order.contact_name,
        "cus_email": order.contact_email,
        "cus_phone": order.contact_phone or "01700000000",
        "cus_add1": order.address or "Dhaka",
        "cus_city": order.city or "Dhaka",
        "cus_country": "Bangladesh",
        "shipping_method": "Courier" if order.fulfillment == "delivery" else "NO",
        "ship_name": order.contact_name,
        "ship_add1": order.address or "Dhaka",
        "ship_city": order.city or "Dhaka",
        "ship_postcode": "1000",
        "ship_country": "Bangladesh",
        "num_of_item": order.items.count(),
        "product_name": names or "The Blooming Chapter order",
        "product_category": "mixed",
        "product_profile": "general",
        "value_a": order.order_number,
    }
    resp = requests.post(f"{_base()}/gwprocess/v4/api.php", data=data, timeout=30)
    body = resp.json()
    if body.get("status") != "SUCCESS" or not body.get("GatewayPageURL"):
        raise SSLCommerzError(body.get("failedreason") or "Could not start SSLCommerz payment.")
    return body


def validate(val_id, expected_tran_id, expected_amount):
    """Server-to-server validation. Never trust the browser POST alone."""
    store_id, store_pass = _creds()
    resp = requests.get(
        f"{_base()}/validator/api/validationserverAPI.php",
        params={"val_id": val_id, "store_id": store_id, "store_passwd": store_pass, "format": "json"},
        timeout=30,
    )
    body = resp.json()
    ok = (
        body.get("status") in ("VALID", "VALIDATED")
        and body.get("tran_id") == expected_tran_id
        and Decimal(str(body.get("amount", "0"))) == Decimal(expected_amount)
    )
    return ok, body
