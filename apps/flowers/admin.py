from django.contrib import admin

from .models import Flower, FlowerCategory


@admin.register(Flower)
class FlowerAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "occasion", "price", "stock", "is_available"]
    list_filter = ["occasion", "is_available", "category"]
    search_fields = ["name", "color"]


admin.site.register(FlowerCategory)
