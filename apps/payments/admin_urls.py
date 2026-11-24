from django.urls import path

from . import views

urlpatterns = [path("payments/", views.AdminPaymentListView.as_view(), name="admin-payments")]
