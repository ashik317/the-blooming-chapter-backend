from rest_framework import serializers

from .models import Author, Book, Category, DigitalPurchase, ReadingProgress, SavedBook


class CategorySerializer(serializers.ModelSerializer):
    book_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description", "book_count"]
        read_only_fields = ["slug"]


class AuthorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Author
        fields = ["id", "name", "slug", "bio", "photo"]
        read_only_fields = ["slug"]


class BookListSerializer(serializers.ModelSerializer):
    author = serializers.StringRelatedField()
    categories = serializers.StringRelatedField(many=True)
    sells_download = serializers.BooleanField(read_only=True)
    sells_physical = serializers.BooleanField(read_only=True)
    has_pdf = serializers.BooleanField(read_only=True)

    class Meta:
        model = Book
        fields = [
            "id", "title", "slug", "author", "categories", "cover", "language",
            "is_free_read", "download_price", "physical_price", "stock",
            "sells_download", "sells_physical", "has_pdf", "is_featured",
        ]


class BookDetailSerializer(BookListSerializer):
    author = AuthorSerializer()
    categories = CategorySerializer(many=True)
    access = serializers.SerializerMethodField()

    class Meta(BookListSerializer.Meta):
        fields = BookListSerializer.Meta.fields + [
            "description", "isbn", "publisher", "published_year", "page_count", "preview_pages", "access",
        ]

    def get_access(self, book):
        user = self.context["request"].user
        owns = book.user_owns_download(user)
        saved = user.is_authenticated and book.saved_by.filter(user=user).exists()
        return {
            "can_read": book.has_pdf,
            "can_read_full": book.has_pdf and book.user_can_read_full(user),
            "can_download": book.has_pdf and owns,
            "owns_download": owns,
            "is_saved": saved,
        }


class BookAdminSerializer(serializers.ModelSerializer):
    """CRM create/update. pdf_file is write-only: it's never exposed as a URL."""

    author_name = serializers.CharField(source="author.name", read_only=True)
    has_pdf = serializers.BooleanField(read_only=True)
    pdf_file = serializers.FileField(write_only=True, required=False, allow_null=True)
    categories = serializers.PrimaryKeyRelatedField(many=True, queryset=Category.objects.all(), required=False)

    class Meta:
        model = Book
        fields = [
            "id", "title", "slug", "author", "author_name", "categories", "description", "cover", "pdf_file",
            "has_pdf", "language", "isbn", "publisher", "published_year", "page_count", "is_free_read",
            "preview_pages", "download_price", "physical_price", "stock", "is_active", "is_featured",
            "views", "created_at",
        ]
        read_only_fields = ["slug", "views", "created_at"]


class DigitalPurchaseSerializer(serializers.ModelSerializer):
    book = BookListSerializer()

    class Meta:
        model = DigitalPurchase
        fields = ["id", "book", "download_count", "created_at"]


class SavedBookSerializer(serializers.ModelSerializer):
    book = BookListSerializer(read_only=True)
    book_id = serializers.PrimaryKeyRelatedField(source="book", queryset=Book.objects.filter(is_active=True), write_only=True)

    class Meta:
        model = SavedBook
        fields = ["id", "book", "book_id", "created_at"]

    def validate(self, attrs):
        if SavedBook.objects.filter(user=self.context["request"].user, book=attrs["book"]).exists():
            raise serializers.ValidationError("Already in your library.")
        return attrs


class ReadingProgressSerializer(serializers.ModelSerializer):
    book = BookListSerializer(read_only=True)

    class Meta:
        model = ReadingProgress
        fields = ["book", "last_page", "updated_at"]
        read_only_fields = ["book", "updated_at"]
