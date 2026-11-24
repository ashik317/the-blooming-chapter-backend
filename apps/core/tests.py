"""End-to-end API smoke tests: auth, reading rules, cart → order → paid → download, chat, CRM."""
import tempfile
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.tokens import make_verify_token
from apps.books.models import Book
from apps.flowers.models import Flower
from apps.orders.models import Order
from apps.orders.services import mark_order_paid
from apps.payments.models import Payment

TMP = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=TMP, PRIVATE_MEDIA_ROOT=TMP, CELERY_TASK_ALWAYS_EAGER=True,
                   EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   REST_FRAMEWORK={"DEFAULT_AUTHENTICATION_CLASSES": ("rest_framework_simplejwt.authentication.JWTAuthentication",),
                                   "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticatedOrReadOnly",),
                                   "DEFAULT_FILTER_BACKENDS": ("django_filters.rest_framework.DjangoFilterBackend",
                                                               "rest_framework.filters.SearchFilter", "rest_framework.filters.OrderingFilter"),
                                   "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
                                   "DEFAULT_THROTTLE_RATES": {"anon": "10000/min", "auth": "10000/min"}})
class FlowTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)

    def login(self, email="reader@thebloomingchapter.local", password="Reader@12345", url="/api/auth/login/"):
        r = self.client.post(url, {"email": email, "password": password}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        return r.data

    def test_register_verify_login(self):
        r = self.client.post("/api/auth/register/", {"email": "new@x.com", "full_name": "New", "phone": "017",
                                                      "password": "Str0ng!Pass", "password2": "Str0ng!Pass"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(len(mail.outbox), 1)
        r = self.client.post("/api/auth/login/", {"email": "new@x.com", "password": "Str0ng!Pass"}, format="json")
        self.assertEqual(r.status_code, 400)  # not verified yet
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.get(email="new@x.com")
        r = self.client.post("/api/auth/verify-email/", {"token": make_verify_token(user)}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.data)
        tokens = self.login("new@x.com", "Str0ng!Pass")
        r = self.client.post("/api/auth/logout/", {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(r.status_code, 200)

    def test_admin_login_rejects_customer(self):
        r = self.client.post("/api/auth/admin/login/", {"email": "reader@thebloomingchapter.local", "password": "Reader@12345"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.login("admin@thebloomingchapter.local", "Admin@12345", "/api/auth/admin/login/")
        self.assertEqual(self.client.get("/api/admin/dashboard/").status_code, 200)

    def test_reading_and_paid_download_flow(self):
        self.login()
        paid_book = Book.objects.get(title="Evening Stories")
        free_book = Book.objects.get(title="Gitanjali")
        self.assertEqual(self.client.get(f"/api/books/{free_book.slug}/read/")["X-Preview"], "false")
        self.assertEqual(self.client.get(f"/api/books/{paid_book.slug}/read/")["X-Preview"], "true")
        self.assertEqual(self.client.get(f"/api/books/{free_book.slug}/download/").status_code, 403)

        flower = Flower.objects.get(name="Pink rose bouquet")
        self.client.post("/api/cart/items/", {"item_type": "book_digital", "product_id": paid_book.id}, format="json")
        self.client.post("/api/cart/items/", {"item_type": "flower", "product_id": flower.id, "quantity": 2}, format="json")
        cart = self.client.get("/api/cart/").data
        self.assertEqual(cart["item_count"], 3)
        r = self.client.post("/api/orders/checkout/", {"fulfillment": "delivery", "contact_phone": "017", "address": "Dhanmondi"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        order = Order.objects.get(order_number=r.data["order_number"])
        self.assertEqual(str(order.total), "2630.00")  # 150 + 2*1200 + 80 delivery

        mark_order_paid(order.id, "bkash", "TRX1")
        mark_order_paid(order.id, "bkash", "TRX1")  # idempotent
        flower.refresh_from_db()
        self.assertEqual(flower.stock, 8)
        self.assertEqual(self.client.get(f"/api/books/{paid_book.slug}/read/")["X-Preview"], "false")
        self.assertEqual(self.client.get(f"/api/books/{paid_book.slug}/download/").status_code, 200)
        self.assertEqual(self.client.get("/api/dashboard/").data["stats"]["books_owned"], 1)

    @mock.patch("apps.payments.bkash.execute_payment")
    @mock.patch("apps.payments.bkash.create_payment")
    def test_bkash_flow(self, create, execute):
        self.login()
        book = Book.objects.get(title="Small Habits, Big Days")
        self.client.post("/api/cart/items/", {"item_type": "book_digital", "product_id": book.id}, format="json")
        order_no = self.client.post("/api/orders/checkout/", {"contact_phone": "017"}, format="json").data["order_number"]
        create.return_value = {"statusCode": "0000", "paymentID": "PAY1", "bkashURL": "https://bkash.test/pay"}
        r = self.client.post("/api/payments/bkash/init/", {"order_number": order_no}, format="json")
        self.assertEqual(r.data["redirect_url"], "https://bkash.test/pay")
        execute.return_value = {"transactionStatus": "Completed", "amount": "99", "trxID": "T1"}
        r = self.client.get("/api/payments/bkash/callback/?paymentID=PAY1&status=success")
        self.assertIn("/payment/success", r["Location"])
        order = Order.objects.get(order_number=order_no)
        self.assertEqual(order.status, "completed")
        self.assertEqual(Payment.objects.get(gateway_ref="PAY1").status, "success")

    def test_chat_and_notifications(self):
        self.login()
        self.assertEqual(self.client.post("/api/chat/messages/", {"body": "Do you have Gitanjali in Bangla?"}, format="json").status_code, 201)
        self.client.credentials()
        self.login("admin@thebloomingchapter.local", "Admin@12345")
        conv = self.client.get("/api/admin/conversations/").data["results"][0]
        self.assertEqual(conv["unread"], 1)
        self.client.post(f"/api/admin/conversations/{conv['id']}/messages/", {"body": "Yes!"}, format="json")
        self.client.credentials()
        self.login()
        self.assertGreaterEqual(self.client.get("/api/notifications/unread-count/").data["unread"], 1)
        self.assertEqual(len(self.client.get("/api/chat/messages/").data), 2)
