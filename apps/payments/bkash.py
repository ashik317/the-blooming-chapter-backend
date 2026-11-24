"""bKash Tokenized Checkout (v1.2.0-beta). Docs: https://developer.bka.sh/"""
import requests
from django.conf import settings
from django.core.cache import cache


class BkashError(Exception):
    pass


def _base():
    if settings.BKASH["SANDBOX"]:
        return "https://tokenized.sandbox.bka.sh/v1.2.0-beta/tokenized/checkout"
    return "https://tokenized.pay.bka.sh/v1.2.0-beta/tokenized/checkout"


def _cfg():
    cfg = settings.BKASH
    if not all([cfg["APP_KEY"], cfg["APP_SECRET"], cfg["USERNAME"], cfg["PASSWORD"]]):
        raise BkashError("bKash is not configured (BKASH_APP_KEY / APP_SECRET / USERNAME / PASSWORD).")
    return cfg


def grant_token():
    """id_token is valid for 1 hour; cache it for 50 minutes."""
    token = cache.get("bkash_id_token")
    if token:
        return token
    cfg = _cfg()
    resp = requests.post(
        f"{_base()}/token/grant",
        json={"app_key": cfg["APP_KEY"], "app_secret": cfg["APP_SECRET"]},
        headers={"username": cfg["USERNAME"], "password": cfg["PASSWORD"], "Accept": "application/json"},
        timeout=30,
    )
    body = resp.json()
    token = body.get("id_token")
    if not token:
        raise BkashError(body.get("statusMessage") or body.get("msg") or "bKash token grant failed.")
    cache.set("bkash_id_token", token, 50 * 60)
    return token


def _headers():
    return {"Authorization": grant_token(), "X-App-Key": _cfg()["APP_KEY"], "Accept": "application/json"}


def create_payment(payment):
    order = payment.order
    resp = requests.post(
        f"{_base()}/create",
        json={
            "mode": "0011",
            "payerReference": order.contact_phone or order.order_number,
            "callbackURL": f"{settings.BACKEND_URL}/api/payments/bkash/callback/",
            "amount": str(payment.amount),
            "currency": "BDT",
            "intent": "sale",
            "merchantInvoiceNumber": payment.tran_id,
        },
        headers=_headers(),
        timeout=30,
    )
    body = resp.json()
    if body.get("statusCode") != "0000" or not body.get("bkashURL"):
        raise BkashError(body.get("statusMessage") or "Could not start bKash payment.")
    return body


def execute_payment(payment_id):
    resp = requests.post(f"{_base()}/execute", json={"paymentID": payment_id}, headers=_headers(), timeout=30)
    return resp.json()


def query_payment(payment_id):
    resp = requests.post(f"{_base()}/payment/status", json={"paymentID": payment_id}, headers=_headers(), timeout=30)
    return resp.json()
