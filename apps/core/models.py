from django.db import models
from django.utils.text import slugify


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


def unique_slug(instance, value, field="slug", max_length=200):
    """Build a slug from `value` that is unique for the instance's model."""
    base = slugify(value)[: max_length - 8] or "item"
    slug, n = base, 2
    model = instance.__class__
    while model.objects.filter(**{field: slug}).exclude(pk=instance.pk).exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


class SluggedModel(TimeStampedModel):
    """Abstract base: fills `slug` from `name`/`title` on first save."""

    slug = models.SlugField(max_length=220, unique=True, blank=True)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, getattr(self, "title", None) or getattr(self, "name", ""))
        super().save(*args, **kwargs)
