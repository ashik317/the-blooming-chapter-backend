from rest_framework import generics, permissions

from apps.core.views import AdminDetailView, AdminListCreateView

from .models import Flower, FlowerCategory
from .serializers import FlowerCategorySerializer, FlowerSerializer


class FlowerCategoryListView(generics.ListAPIView):
    serializer_class = FlowerCategorySerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None
    queryset = FlowerCategory.objects.all()


class FlowerListView(generics.ListAPIView):
    serializer_class = FlowerSerializer
    permission_classes = [permissions.AllowAny]
    filterset_fields = ["occasion", "color", "is_featured", "category__slug"]
    search_fields = ["name", "description", "color"]
    ordering_fields = ["price", "created_at", "name"]
    queryset = Flower.objects.filter(is_available=True).select_related("category")


class FlowerDetailView(generics.RetrieveAPIView):
    serializer_class = FlowerSerializer
    permission_classes = [permissions.AllowAny]
    lookup_field = "slug"
    queryset = Flower.objects.filter(is_available=True).select_related("category")


class AdminFlowerListCreateView(AdminListCreateView):
    serializer_class = FlowerSerializer
    queryset = Flower.objects.select_related("category")
    filterset_fields = ["occasion", "is_available", "category"]
    search_fields = ["name", "color"]
    ordering_fields = ["stock", "price", "created_at"]


class AdminFlowerDetailView(AdminDetailView):
    serializer_class = FlowerSerializer
    queryset = Flower.objects.all()


class AdminFlowerCategoryListCreateView(AdminListCreateView):
    serializer_class = FlowerCategorySerializer
    queryset = FlowerCategory.objects.all()
    pagination_class = None


class AdminFlowerCategoryDetailView(AdminDetailView):
    serializer_class = FlowerCategorySerializer
    queryset = FlowerCategory.objects.all()
