from django.urls import path

from . import views

urlpatterns = [
    path("menu-items/", views.AdminMenuItemListCreateView.as_view(), name="admin-menu-items"),
    path("menu-items/<int:pk>/", views.AdminMenuItemDetailView.as_view(), name="admin-menu-item-detail"),
    path("menu-categories/", views.AdminMenuCategoryListCreateView.as_view(), name="admin-menu-categories"),
    path("menu-categories/<int:pk>/", views.AdminMenuCategoryDetailView.as_view(), name="admin-menu-category-detail"),
]
