import django_filters

from .models import Book


class BookFilter(django_filters.FilterSet):
    category = django_filters.CharFilter(field_name="categories__slug")
    author = django_filters.CharFilter(field_name="author__slug")
    min_price = django_filters.NumberFilter(field_name="physical_price", lookup_expr="gte")
    max_price = django_filters.NumberFilter(field_name="physical_price", lookup_expr="lte")
    physical = django_filters.BooleanFilter(field_name="physical_price", lookup_expr="isnull", exclude=True)
    downloadable = django_filters.BooleanFilter(field_name="download_price", lookup_expr="isnull", exclude=True)

    class Meta:
        model = Book
        fields = ["category", "author", "is_free_read", "is_featured", "language"]
