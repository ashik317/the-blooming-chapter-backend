from django.urls import path

from . import views

urlpatterns = [
    path("", views.MyPaymentListView.as_view(), name="my-payments"),
    path("sslcommerz/init/", views.SSLCommerzInitView.as_view(), name="ssl-init"),
    path("sslcommerz/success/", views.SSLCommerzSuccessView.as_view(), name="ssl-success"),
    path("sslcommerz/fail/", views.SSLCommerzFailView.as_view(), name="ssl-fail"),
    path("sslcommerz/cancel/", views.SSLCommerzCancelView.as_view(), name="ssl-cancel"),
    path("sslcommerz/ipn/", views.SSLCommerzIPNView.as_view(), name="ssl-ipn"),
    path("bkash/init/", views.BkashCreateView.as_view(), name="bkash-init"),
    path("bkash/callback/", views.BkashCallbackView.as_view(), name="bkash-callback"),
]
