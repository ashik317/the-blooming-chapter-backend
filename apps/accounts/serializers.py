from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()


def tokens_for(user):
    """Create a new access + refresh token pair for this user."""
    refresh = RefreshToken.for_user(user)
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


def _validate_password(password, user, field="password"):
    """Run Django's password rules and return errors under the right field (400, not 500)."""
    try:
        password_validation.validate_password(password, user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError({field: list(exc.messages)})


# Users
class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="get_full_name", read_only=True)
    display_name = serializers.CharField(read_only=True)
    title_display = serializers.CharField(source="get_title_display", read_only=True)
    role_display = serializers.CharField(source="get_role_display", read_only=True)
    has_password = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "alias",
            "email",
            "title",
            "title_display",
            "first_name",
            "last_name",
            "full_name",
            "display_name",
            "phone",
            "address",
            "city",
            "avatar",
            "role",
            "role_display",
            "is_email_verified",
            "is_staff",
            "has_password",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "alias",
            "email",
            "role",
            "is_email_verified",
            "is_staff",
            "created_at",
        ]

    def get_has_password(self, obj):
        return obj.has_usable_password()


class LoginUserSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="get_full_name", read_only=True)
    role = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = User
        fields = [
            "full_name",
            "role",
            "last_login"
        ]


# Registration & email verification
class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    confirm_password = serializers.CharField(write_only=True, style={"input_type": "password"})

    class Meta:
        model = User
        fields = [
            "email",
            "title",
            "first_name",
            "last_name",
            "phone",
            "password",
            "confirm_password",
        ]
        extra_kwargs = {
            "first_name": {"required": True, "allow_blank": False},
            "title": {"required": False},
            "last_name": {"required": False},
            "phone": {"required": False},
        }

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return email

    def validate(self, attrs):
        if attrs["password"] != attrs.pop("confirm_password"):
            raise serializers.ValidationError({"confirm_password": "Passwords do not match."})
        user = User(email=attrs["email"], first_name=attrs.get("first_name", ""))
        _validate_password(attrs["password"], user)
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        return User.objects.create_user(password=password, **validated_data)


class VerifyEmailCodeSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.RegexField(
        r"^\d{6}$",
        error_messages={"invalid": "Enter the 6-digit code."},
    )


class EmailSerializer(serializers.Serializer):
    email = serializers.EmailField()


# Login/logout
class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        email = attrs["email"].strip().lower()
        user = authenticate(self.context["request"], email=email, password=attrs["password"])

        if not user:
            inactive = User.objects.filter(email__iexact=email, is_active=False).first()
            if inactive and inactive.check_password(attrs["password"]):
                raise serializers.ValidationError("This account is disabled.")
            raise serializers.ValidationError("Invalid email or password.")

        if settings.REQUIRE_EMAIL_VERIFICATION and not user.is_email_verified and not user.is_shop_staff:
            raise serializers.ValidationError(
                {"code": "email_not_verified", "detail": "Please verify your email first."}
            )

        attrs["user"] = user
        return attrs


class RefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class GoogleLoginSerializer(serializers.Serializer):
    credential = serializers.CharField(help_text="Google ID token from Google Identity Services")


# ---- Passwords --------------------------------------------------------------------
class ChangePasswordSerializer(serializers.Serializer):
    """Change password, or SET one for Google accounts that have none (old_password not needed then)."""

    old_password = serializers.CharField(required=False, allow_blank=True)
    new_password = serializers.CharField(min_length=8)

    def validate(self, attrs):
        user = self.context["request"].user
        if user.has_usable_password() and not user.check_password(attrs.get("old_password") or ""):
            raise serializers.ValidationError({"old_password": "Current password is incorrect."})
        _validate_password(attrs["new_password"], user, field="new_password")
        return attrs


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(min_length=8)