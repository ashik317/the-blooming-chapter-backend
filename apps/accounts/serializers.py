from django.conf import settings
import logging
from django.contrib.auth import authenticate, get_user_model, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import Throttled, APIException
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth.hashers import make_password, check_password
from django.utils import timezone

from apps.accounts.code import send_verification_code, CodeError, check_verification_code
from apps.accounts.emails import send_pending_code
from apps.accounts.models import PendingRegistration
from apps.notifications.services import notify

User = get_user_model()
logger = logging.getLogger(__name__)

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
            "id",
            "email",
            "title",
            "first_name",
            "last_name",
            "phone",
            "role",
            "is_email_verified",
            "created_at",
            "password",
            "confirm_password",
        ]
        read_only_fields = ["id", "role", "is_email_verified", "created_at"]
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
        validated_data["phone"] = (validated_data.get("phone") or "").strip() or None

        # Verification OFF: create the user right away
        if not settings.REQUIRE_EMAIL_VERIFICATION:
            user = User.objects.create_user(password=password, **validated_data)
            self.detail = "Account created. You can log in now."
            notify(
                user,
                f"Welcome to {settings.SITE_NAME}!",
                "Explore books, coffee and flowers.",
                kind="account",
            )
            return user

        email = validated_data.pop("email")
        pending, _ = PendingRegistration.objects.update_or_create(
            email=email,
            defaults={
                "data": validated_data,
                "password_hash": make_password(password),
                "code_hash": "",
                "attempts": 0,
                "expires_at": timezone.now(),
            },
        )

        try:
            send_pending_code(pending)
            self.detail = "We sent a 6-digit code to your email. Enter it to finish registration."
        except Exception:
            logger.exception("Could not send verification code to %s", email)
            self.detail = (
                "We couldn't send the verification email. "
                "Please tap 'Resend code' to finish registration."
            )
        return pending

    def to_representation(self, instance):
        if isinstance(instance, PendingRegistration):
            return {"email": instance.email}
        return super().to_representation(instance)


class EmailSendFailed(APIException):
    status_code = 503
    default_detail = "We couldn't send the email right now. Please try again in a minute."


class VerifyEmailCodeSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.RegexField(r"^\d{6}$", error_messages={"invalid": "Enter the 6-digit code."})

    def validate(self, attrs):
        email = attrs["email"].strip().lower()
        code = attrs["code"]
        attrs["email"] = email

        # New flow: pending sign-up
        pending = PendingRegistration.objects.filter(email__iexact=email).first()
        if pending:
            if pending.is_expired():
                raise serializers.ValidationError({"detail": "This code has expired. Tap 'Resend code'."})
            if pending.attempts >= PendingRegistration.MAX_ATTEMPTS:
                raise serializers.ValidationError({"detail": "Too many wrong attempts. Tap 'Resend code'."})
            if not check_password(code, pending.code_hash):
                pending.attempts += 1
                pending.save(update_fields=["attempts"])
                raise serializers.ValidationError({"detail": "Wrong code or email."})
            attrs["pending"] = pending
            return attrs

        user = User.objects.filter(email__iexact=email).first()
        if not user:
            raise serializers.ValidationError({"detail": "Wrong code or email."})
        if user.is_email_verified:
            raise serializers.ValidationError({"detail": "Your email is already verified. You can log in."})
        try:
            check_verification_code(user, code)
        except CodeError as exc:
            raise serializers.ValidationError({"detail": str(exc)})
        attrs["user"] = user
        return attrs

    def verify(self, request):
        """Create the user (new flow) and return the response body."""
        pending = self.validated_data.get("pending")
        if not pending:
            return {"detail": "Email verified. You can log in now."}

        with transaction.atomic():
            if User.objects.filter(email__iexact=pending.email).exists():
                pending.delete()
                raise serializers.ValidationError({"detail": "This email is already registered. Please log in."})
            user = User.objects.create_user(email=pending.email, password=None, **pending.data)
            user.password = pending.password_hash  # already hashed at sign-up
            user.is_email_verified = True
            user.save()
            pending.delete()

        notify(user, f"Welcome to {settings.SITE_NAME}!", "Explore books, coffee and flowers.", kind="account")

        refresh = RefreshToken.for_user(user)
        return {
            "detail": "Email verified. Welcome!",
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "user": UserSerializer(user, context={"request": request}).data,
        }


class EmailSerializer(serializers.Serializer):
    email = serializers.EmailField()

    RESEND_SECONDS = 60

    def resend(self):
        email = self.validated_data["email"].strip().lower()

        # New flow: pending sign-up
        pending = PendingRegistration.objects.filter(email__iexact=email).first()
        if pending:
            sent_at = pending.expires_at - PendingRegistration.CODE_TTL
            wait = self.RESEND_SECONDS - int((timezone.now() - sent_at).total_seconds())
            if wait > 0:
                raise Throttled(wait=wait, detail=f"Please wait {wait}s before asking for a new code.")
            try:
                send_pending_code(pending)
            except Exception:
                logger.exception("Could not resend code to %s", email)
                raise EmailSendFailed()
            return {"detail": f"A new 6-digit code was sent to {email}.", "resend_in": self.RESEND_SECONDS}


        user = User.objects.filter(email__iexact=email).first()
        if not user:
            raise serializers.ValidationError({"detail": "No account found with this email."})
        if user.is_email_verified:
            raise serializers.ValidationError({"detail": "This email is already verified. You can log in."})
        try:
            send_verification_code(user)
        except CodeError as exc:
            raise Throttled(detail=str(exc))
        except Exception:
            logger.exception("Could not resend verification code to %s", email)
            raise EmailSendFailed()
        return {"detail": f"A new 6-digit code was sent to {email}.", "resend_in": self.RESEND_SECONDS}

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