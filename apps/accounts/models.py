import os
import uuid
from datetime import timedelta
from django.utils import timezone
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils.translation import gettext_lazy as _
from apps.accounts.choices import NameTitleChoices, UserRoleChoices
from common.models import CreatedAtUpdatedAtBaseModel


def avatar_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"avatars/{uuid.uuid4().hex}{ext}"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("The email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", UserRoleChoices.CUSTOMER)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", UserRoleChoices.DIRECTOR)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_email_verified", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin, CreatedAtUpdatedAtBaseModel):
    email = models.EmailField(unique=True, db_index=True)
    role = models.CharField(
        max_length=16,
        choices=UserRoleChoices.choices,
        default=UserRoleChoices.CUSTOMER,
        db_index=True,
    )
    phone = models.CharField(
        db_index=True, max_length=20, null=True, blank=True, default=None
    )
    title = models.CharField(
        max_length=16,
        choices=NameTitleChoices.choices,
        null=True,
        blank=True,
    )
    first_name = models.CharField(max_length=64)
    last_name = models.CharField(max_length=64, blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=80, blank=True, default="Dhaka")
    avatar = models.ImageField(upload_to=avatar_upload_path, blank=True, null=True)
    is_email_verified = models.BooleanField(default=False)
    is_staff = models.BooleanField(
        _("staff status"),
        default=False,
        help_text=_("Designates whether the user can log into this admin site."),
    )
    is_active = models.BooleanField(
        _("active"),
        default=True,
        help_text=_("Designates whether this user should be treated as active."),
    )

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["first_name"]

    class Meta:
        ordering = ["-created_at", "-updated_at"]


    @property
    def is_director(self):
        return self.role == UserRoleChoices.DIRECTOR

    @property
    def is_admin(self):
        return self.role == UserRoleChoices.ADMIN

    @property
    def is_customer(self):
        return self.role == UserRoleChoices.CUSTOMER

    @property
    def is_shop_staff(self):
        """Director or Admin: anyone who works in the shop."""
        return self.role in (UserRoleChoices.DIRECTOR, UserRoleChoices.ADMIN)

    def save(self, *args, **kwargs):
        # Directors and Admins can open Django admin; customers cannot.
        self.is_staff = self.is_shop_staff
        super().save(*args, **kwargs)

    def get_full_name(self):
        title = self.get_title_display() if self.title else None
        parts = [title, self.first_name, self.last_name]
        return " ".join(filter(None, parts)).strip()

    def get_name(self):
        return " ".join(filter(None, [self.first_name, self.last_name])).strip()

    def get_short_name(self):
        return self.first_name or self.email.split("@")[0]

    @property
    def full_name(self):
        return self.get_full_name()

    @property
    def display_name(self):
        return self.get_name() or self.email.split("@")[0]

    def __str__(self):
        name = self.get_name()
        return f"{name or 'User'} - {self.email}"


class PendingRegistration(CreatedAtUpdatedAtBaseModel):
    """Sign-up waiting for email verification. Becomes a User only after the correct code."""
    email = models.EmailField(unique=True, db_index=True)
    data = models.JSONField(default=dict)  # title, first_name, last_name, phone
    password_hash = models.CharField(max_length=255)
    code_hash = models.CharField(max_length=255, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()

    CODE_TTL = timedelta(minutes=15)
    MAX_ATTEMPTS = 5

    class Meta:
        ordering = ["-created_at"]

    def is_expired(self):
        return timezone.now() > self.expires_at

    def __str__(self):
        return f"Pending: {self.email}"


class EmailVerificationCode(models.Model):
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="email_verification_codes"
    )
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_used", "expires_at"])]

    def __str__(self):
        return f"Code for {self.user.email} ({'used' if self.is_used else 'active'})"
