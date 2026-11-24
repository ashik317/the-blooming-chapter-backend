import io
import re

from django.db.models import Count, F, Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from pypdf import PdfReader, PdfWriter
from rest_framework import generics, permissions
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.core.views import AdminDetailView, AdminListCreateView

from . import serializers as s
from .filters import BookFilter
from .models import Author, Book, Category, DigitalPurchase, ReadingProgress, SavedBook


def _safe_filename(title):
    return (re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-") or "book") + ".pdf"


class CategoryListView(generics.ListAPIView):
    serializer_class = s.CategorySerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None
    queryset = Category.objects.annotate(book_count=Count("books", filter=Q(books__is_active=True)))


class AuthorListView(generics.ListAPIView):
    serializer_class = s.AuthorSerializer
    permission_classes = [permissions.AllowAny]
    queryset = Author.objects.all()
    search_fields = ["name"]


class BookListView(generics.ListAPIView):
    serializer_class = s.BookListSerializer
    permission_classes = [permissions.AllowAny]
    filterset_class = BookFilter
    search_fields = ["title", "author__name", "isbn", "description"]
    ordering_fields = ["created_at", "title", "physical_price", "views"]

    def get_queryset(self):
        return Book.objects.filter(is_active=True).select_related("author").prefetch_related("categories").distinct()


class BookDetailView(generics.RetrieveAPIView):
    serializer_class = s.BookDetailSerializer
    permission_classes = [permissions.AllowAny]
    lookup_field = "slug"
    queryset = Book.objects.filter(is_active=True).select_related("author").prefetch_related("categories")

    def retrieve(self, request, *args, **kwargs):
        Book.objects.filter(slug=kwargs["slug"]).update(views=F("views") + 1)
        return super().retrieve(request, *args, **kwargs)


class BookReadView(generics.GenericAPIView):
    """
    Stream the PDF for the online reader (inline, never as a download).
    Free books / owners get the full file; everyone else gets the first `preview_pages` pages.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, slug):
        book = get_object_or_404(Book, slug=slug, is_active=True)
        if not book.has_pdf:
            raise NotFound("This book has no digital edition.")
        if book.user_can_read_full(request.user):
            resp = FileResponse(book.pdf_file.open("rb"), content_type="application/pdf")
            resp["X-Preview"] = "false"
        else:
            with book.pdf_file.open("rb") as fh:
                reader = PdfReader(fh)
                writer = PdfWriter()
                for page in reader.pages[: max(1, book.preview_pages)]:
                    writer.add_page(page)
                buf = io.BytesIO()
                writer.write(buf)
            buf.seek(0)
            resp = FileResponse(buf, content_type="application/pdf")
            resp["X-Preview"] = "true"
        resp["Content-Disposition"] = "inline"
        resp["Cache-Control"] = "no-store"
        resp["Access-Control-Expose-Headers"] = "X-Preview"
        return resp


class BookDownloadView(generics.GenericAPIView):
    """Download the PDF: only after the download was bought (or for staff)."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, slug):
        book = get_object_or_404(Book, slug=slug, is_active=True)
        if not book.has_pdf:
            raise NotFound("This book has no digital edition.")
        if not book.user_owns_download(request.user):
            raise PermissionDenied("Buy the download to save this book.")
        DigitalPurchase.objects.filter(user=request.user, book=book).update(download_count=F("download_count") + 1)
        return FileResponse(book.pdf_file.open("rb"), as_attachment=True, filename=_safe_filename(book.title))


class ReadingProgressView(generics.RetrieveUpdateAPIView):
    serializer_class = s.ReadingProgressSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        book = get_object_or_404(Book, slug=self.kwargs["slug"], is_active=True)
        obj, _ = ReadingProgress.objects.get_or_create(user=self.request.user, book=book)
        return obj


class ContinueReadingView(generics.ListAPIView):
    serializer_class = s.ReadingProgressSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return ReadingProgress.objects.filter(user=self.request.user).select_related("book__author")


class SavedBookListCreateView(generics.ListCreateAPIView):
    serializer_class = s.SavedBookSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return SavedBook.objects.filter(user=self.request.user).select_related("book__author")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class SavedBookDeleteView(generics.DestroyAPIView):
    permission_classes = [permissions.IsAuthenticated]
    lookup_field = "book__slug"
    lookup_url_kwarg = "slug"

    def get_queryset(self):
        return SavedBook.objects.filter(user=self.request.user)


class MyPurchasesView(generics.ListAPIView):
    serializer_class = s.DigitalPurchaseSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return DigitalPurchase.objects.filter(user=self.request.user).select_related("book__author")


# ---- CRM ---------------------------------------------------------------------
class AdminBookListCreateView(AdminListCreateView):
    serializer_class = s.BookAdminSerializer
    queryset = Book.objects.select_related("author").prefetch_related("categories")
    search_fields = ["title", "author__name", "isbn"]
    filterset_fields = ["is_active", "is_featured", "is_free_read"]
    ordering_fields = ["created_at", "title", "stock", "views"]


class AdminBookDetailView(AdminDetailView):
    serializer_class = s.BookAdminSerializer
    queryset = Book.objects.all()


class AdminCategoryListCreateView(AdminListCreateView):
    serializer_class = s.CategorySerializer
    queryset = Category.objects.annotate(book_count=Count("books"))
    pagination_class = None


class AdminCategoryDetailView(AdminDetailView):
    serializer_class = s.CategorySerializer
    queryset = Category.objects.all()


class AdminAuthorListCreateView(AdminListCreateView):
    serializer_class = s.AuthorSerializer
    queryset = Author.objects.all()
    pagination_class = None
    search_fields = ["name"]


class AdminAuthorDetailView(AdminDetailView):
    serializer_class = s.AuthorSerializer
    queryset = Author.objects.all()
