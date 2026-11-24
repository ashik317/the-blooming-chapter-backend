from rest_framework import generics, permissions

from apps.core.views import AdminDetailView, AdminListCreateView

from .models import MenuCategory, MenuItem
from .serializers import MenuCategorySerializer, MenuItemSerializer


class MenuCategoryListView(generics.ListAPIView):
    serializer_class = MenuCategorySerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None
    queryset = MenuCategory.objects.all()


class MenuItemListView(generics.ListAPIView):
    serializer_class = MenuItemSerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None
    filterset_fields = ["kind", "is_featured", "category__slug"]
    search_fields = ["name", "description"]
    ordering_fields = ["price", "name"]
    queryset = MenuItem.objects.filter(is_available=True).select_related("category")


class MenuItemDetailView(generics.RetrieveAPIView):
    serializer_class = MenuItemSerializer
    permission_classes = [permissions.AllowAny]
    lookup_field = "slug"
    queryset = MenuItem.objects.select_related("category")


class AdminMenuItemListCreateView(AdminListCreateView):
    serializer_class = MenuItemSerializer
    queryset = MenuItem.objects.select_related("category")
    filterset_fields = ["kind", "is_available", "category"]
    search_fields = ["name"]


class AdminMenuItemDetailView(AdminDetailView):
    serializer_class = MenuItemSerializer
    queryset = MenuItem.objects.all()


class AdminMenuCategoryListCreateView(AdminListCreateView):
    serializer_class = MenuCategorySerializer
    queryset = MenuCategory.objects.all()
    pagination_class = None


class AdminMenuCategoryDetailView(AdminDetailView):
    serializer_class = MenuCategorySerializer
    queryset = MenuCategory.objects.all()
