from django.urls import path

from . import views

urlpatterns = [
    path("flowers/", views.AdminFlowerListCreateView.as_view(), name="admin-flowers"),
    path("flowers/<int:pk>/", views.AdminFlowerDetailView.as_view(), name="admin-flower-detail"),
    path("flower-categories/", views.AdminFlowerCategoryListCreateView.as_view(), name="admin-flower-categories"),
    path("flower-categories/<int:pk>/", views.AdminFlowerCategoryDetailView.as_view(), name="admin-flower-category-detail"),
]
