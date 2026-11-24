from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import SluggedModel


class FlowerCategory(SluggedModel):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "flower categories"

    def __str__(self):
        return self.name


class Flower(SluggedModel):
    class Occasion(models.TextChoices):
        ANY = "any", "Any occasion"
        BIRTHDAY = "birthday", "Birthday"
        LOVE = "love", "Love & anniversary"
        WEDDING = "wedding", "Wedding"
        CONGRATS = "congrats", "Congratulations"
        SYMPATHY = "sympathy", "Sympathy"
        FESTIVAL = "festival", "Festival"

    category = models.ForeignKey(FlowerCategory, on_delete=models.PROTECT, related_name="flowers")
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="flowers/", blank=True, null=True)
    color = models.CharField(max_length=40, blank=True)
    occasion = models.CharField(max_length=20, choices=Occasion.choices, default=Occasion.ANY)
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    stock = models.PositiveIntegerField(default=0)
    is_available = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name
