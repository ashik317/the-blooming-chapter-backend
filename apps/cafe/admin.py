from django.contrib import admin

from .models import MenuCategory, MenuItem


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "kind", "price", "is_available"]
    list_filter = ["kind", "is_available", "category"]
    search_fields = ["name"]


admin.site.register(MenuCategory)
