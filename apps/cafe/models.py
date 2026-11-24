from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import SluggedModel


class MenuCategory(SluggedModel):
    name = models.CharField(max_length=100, unique=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "menu categories"

    def __str__(self):
        return self.name


class MenuItem(SluggedModel):
    class Kind(models.TextChoices):
        COFFEE = "coffee", "Coffee"
        TEA = "tea", "Tea"
        COLD = "cold", "Cold drink"
        SNACK = "snack", "Snack"
        DESSERT = "dessert", "Dessert"

    category = models.ForeignKey(MenuCategory, on_delete=models.PROTECT, related_name="items")
    name = models.CharField(max_length=150)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.COFFEE)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="menu/", blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    is_available = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)

    class Meta:
        ordering = ["category__sort_order", "name"]

    def __str__(self):
        return self.name
