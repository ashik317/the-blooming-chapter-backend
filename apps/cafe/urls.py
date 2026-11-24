from django.urls import path

from . import views

urlpatterns = [
    path("categories/", views.MenuCategoryListView.as_view(), name="menu-categories"),
    path("items/", views.MenuItemListView.as_view(), name="menu-items"),
    path("items/<slug:slug>/", views.MenuItemDetailView.as_view(), name="menu-item-detail"),
]
