from django.urls import path

from . import views

urlpatterns = [
    path("orders/", views.AdminOrderListView.as_view(), name="admin-orders"),
    path("orders/<int:pk>/", views.AdminOrderDetailView.as_view(), name="admin-order-detail"),
]
