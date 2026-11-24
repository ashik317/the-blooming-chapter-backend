from rest_framework import serializers

from .models import MenuCategory, MenuItem


class MenuCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = MenuCategory
        fields = ["id", "name", "slug", "sort_order"]
        read_only_fields = ["slug"]


class MenuItemSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = MenuItem
        fields = [
            "id", "name", "slug", "category", "category_name", "kind", "description", "image",
            "price", "is_available", "is_featured", "created_at",
        ]
        read_only_fields = ["slug", "created_at"]
