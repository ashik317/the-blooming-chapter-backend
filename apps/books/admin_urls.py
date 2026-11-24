from django.urls import path

from . import views

urlpatterns = [
    path("books/", views.AdminBookListCreateView.as_view(), name="admin-books"),
    path("books/<int:pk>/", views.AdminBookDetailView.as_view(), name="admin-book-detail"),
    path("book-categories/", views.AdminCategoryListCreateView.as_view(), name="admin-book-categories"),
    path("book-categories/<int:pk>/", views.AdminCategoryDetailView.as_view(), name="admin-book-category-detail"),
    path("authors/", views.AdminAuthorListCreateView.as_view(), name="admin-authors"),
    path("authors/<int:pk>/", views.AdminAuthorDetailView.as_view(), name="admin-author-detail"),
]
