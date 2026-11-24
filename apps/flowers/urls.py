from django.urls import path

from . import views

urlpatterns = [
    path("", views.FlowerListView.as_view(), name="flowers"),
    path("categories/", views.FlowerCategoryListView.as_view(), name="flower-categories"),
    path("<slug:slug>/", views.FlowerDetailView.as_view(), name="flower-detail"),
]
