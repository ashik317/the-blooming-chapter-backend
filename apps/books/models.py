from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models

from apps.core.models import SluggedModel, TimeStampedModel


def private_storage():
    """Storage outside MEDIA_ROOT: PDFs are only reachable through the read/download API.
    A callable, so migrations store a reference instead of a machine-specific path."""
    return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)


class Category(SluggedModel):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Author(SluggedModel):
    name = models.CharField(max_length=150)
    bio = models.TextField(blank=True)
    photo = models.ImageField(upload_to="authors/", blank=True, null=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Book(SluggedModel):
    title = models.CharField(max_length=255)
    author = models.ForeignKey(Author, on_delete=models.PROTECT, related_name="books")
    categories = models.ManyToManyField(Category, related_name="books", blank=True)
    description = models.TextField(blank=True)
    cover = models.ImageField(upload_to="covers/", blank=True, null=True)
    pdf_file = models.FileField(
        storage=private_storage, upload_to="books/", blank=True, null=True,
        validators=[FileExtensionValidator(["pdf"])],
    )
    language = models.CharField(max_length=40, default="English")
    isbn = models.CharField(max_length=20, blank=True)
    publisher = models.CharField(max_length=150, blank=True)
    published_year = models.PositiveIntegerField(blank=True, null=True)
    page_count = models.PositiveIntegerField(blank=True, null=True)

    # Reading online
    is_free_read = models.BooleanField(default=False, help_text="Anyone logged in can read the full PDF online.")
    preview_pages = models.PositiveIntegerField(default=10, help_text="Pages shown online for non-free books.")
    # Selling the PDF download (blank = not for sale as download)
    download_price = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True, validators=[MinValueValidator(0)]
    )
    # Selling the printed book (blank = no printed copy)
    physical_price = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True, validators=[MinValueValidator(0)]
    )
    stock = models.PositiveIntegerField(default=0)

    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    views = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def has_pdf(self):
        return bool(self.pdf_file)

    @property
    def sells_download(self):
        return self.has_pdf and self.download_price is not None

    @property
    def sells_physical(self):
        return self.physical_price is not None

    def user_owns_download(self, user):
        if not user or not user.is_authenticated:
            return False
        return user.is_staff or self.digital_purchases.filter(user=user).exists()

    def user_can_read_full(self, user):
        return self.is_free_read or self.user_owns_download(user)


class DigitalPurchase(TimeStampedModel):
    """Created when an order containing a book download is paid. Grants download + full reading."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="digital_purchases")
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="digital_purchases")
    order = models.ForeignKey("orders.Order", on_delete=models.SET_NULL, null=True, blank=True)
    download_count = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ("user", "book")
        ordering = ["-created_at"]


class SavedBook(TimeStampedModel):
    """The user's personal reading list ("My library")."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_books")
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="saved_by")

    class Meta:
        unique_together = ("user", "book")
        ordering = ["-created_at"]


class ReadingProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reading_progress")
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="reading_progress")
    last_page = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("user", "book")
        ordering = ["-updated_at"]
