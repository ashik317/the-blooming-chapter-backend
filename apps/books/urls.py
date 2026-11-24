from django.urls import path

from . import views

urlpatterns = [
    path("", views.BookListView.as_view(), name="books"),
    path("categories/", views.CategoryListView.as_view(), name="book-categories"),
    path("authors/", views.AuthorListView.as_view(), name="book-authors"),
    path("library/", views.SavedBookListCreateView.as_view(), name="library"),
    path("library/<slug:slug>/", views.SavedBookDeleteView.as_view(), name="library-remove"),
    path("my-purchases/", views.MyPurchasesView.as_view(), name="my-purchases"),
    path("continue-reading/", views.ContinueReadingView.as_view(), name="continue-reading"),
    path("<slug:slug>/", views.BookDetailView.as_view(), name="book-detail"),
    path("<slug:slug>/read/", views.BookReadView.as_view(), name="book-read"),
    path("<slug:slug>/download/", views.BookDownloadView.as_view(), name="book-download"),
    path("<slug:slug>/progress/", views.ReadingProgressView.as_view(), name="book-progress"),
]
