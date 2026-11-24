from django.urls import path

from . import views

urlpatterns = [
    path("cart/", views.CartView.as_view(), name="cart"),
    path("cart/items/", views.CartItemAddView.as_view(), name="cart-add"),
    path("cart/items/<int:pk>/", views.CartItemDetailView.as_view(), name="cart-item"),
    path("cart/clear/", views.CartClearView.as_view(), name="cart-clear"),
    path("orders/checkout/", views.CheckoutView.as_view(), name="checkout"),
    path("orders/", views.MyOrderListView.as_view(), name="my-orders"),
    path("orders/<str:order_number>/", views.MyOrderDetailView.as_view(), name="my-order-detail"),
    path("orders/<str:order_number>/cancel/", views.MyOrderCancelView.as_view(), name="my-order-cancel"),
]
