from django.contrib import admin

from .models import Author, Book, Category, DigitalPurchase, ReadingProgress, SavedBook


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ["title", "author", "is_free_read", "download_price", "physical_price", "stock", "is_active"]
    list_filter = ["is_active", "is_featured", "is_free_read", "categories"]
    search_fields = ["title", "author__name", "isbn"]
    filter_horizontal = ["categories"]


admin.site.register(Category)
admin.site.register(Author)
admin.site.register(DigitalPurchase)
admin.site.register(SavedBook)
admin.site.register(ReadingProgress)
