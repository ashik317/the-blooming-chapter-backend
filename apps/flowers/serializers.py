from rest_framework import serializers

from .models import Flower, FlowerCategory


class FlowerCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = FlowerCategory
        fields = ["id", "name", "slug", "description"]
        read_only_fields = ["slug"]


class FlowerSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = Flower
        fields = [
            "id", "name", "slug", "category", "category_name", "description", "image", "color",
            "occasion", "price", "stock", "is_available", "is_featured", "created_at",
        ]
        read_only_fields = ["slug", "created_at"]
