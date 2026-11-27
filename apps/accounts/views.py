import logging
from django.conf import settings
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.models import update_last_login
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.permissions import IsStaff
from apps.notifications.services import notify

from .emails import send_password_reset_email
from .code import CodeError, check_verification_code, send_verification_code
from .serializers import (
    ChangePasswordSerializer,
    EmailSerializer,
    GoogleLoginSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    RefreshSerializer,
    RegisterSerializer,
    UserSerializer,
    VerifyEmailCodeSerializer, LoginUserSerializer,
)
from .tokens import read_reset_uid

User = get_user_model()
logger = logging.getLogger(__name__)


class AuthThrottleMixin:
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class RegisterView(AuthThrottleMixin, generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]

    def perform_create(self, serializer):
        user = serializer.save()
        self.email_sent = True

        if settings.REQUIRE_EMAIL_VERIFICATION:
            try:
                send_verification_code(user, enforce_cooldown=False)
            except Exception:
                logger.exception("Could not send verification email to %s", user.email)
                self.email_sent = False

        notify(
            user,
            f"Welcome to {settings.SITE_NAME}!",
            "Explore books, coffee and flowers.",
            kind="account",
        )

    def create(self, request, *args, **kwargs):
        super().create(request, *args, **kwargs)

        if not settings.REQUIRE_EMAIL_VERIFICATION:
            detail = "Account created. You can log in now."
        elif self.email_sent:
            detail = "Account created. We sent a 6-digit code to your email."
        else:
            detail = (
                "Account created, but we couldn't send the verification email. "
                "Please tap 'Resend code'."
            )

        return Response({"detail": detail}, status=status.HTTP_201_CREATED)


class VerifyEmailView(AuthThrottleMixin, generics.GenericAPIView):
    serializer_class = VerifyEmailCodeSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)

        user = User.objects.filter(email__iexact=ser.validated_data["email"]).first()
        if not user:
            return Response({"detail": "Wrong code or email."}, status=400)
        if user.is_email_verified:
            return Response({"detail": "Your email is already verified. You can log in."})

        try:
            check_verification_code(user, ser.validated_data["code"])
        except CodeError as exc:
            return Response({"detail": str(exc)}, status=400)

        return Response({"detail": "Email verified. You can log in now."})


class ResendVerificationView(AuthThrottleMixin, generics.GenericAPIView):
    serializer_class = EmailSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        email = ser.validated_data["email"]

        user = User.objects.filter(email__iexact=email).first()
        if not user:
            return Response({"detail": "No account found with this email."}, status=404)

        if user.is_email_verified:
            return Response({"detail": "This email is already verified. You can log in."}, status=400)

        try:
            send_verification_code(user)
        except CodeError as exc:  # asked again too soon
            return Response({"detail": str(exc)}, status=429)
        except Exception:
            logger.exception("Could not resend verification code to %s", user.email)
            return Response(
                {"detail": "We couldn't send the email right now. Please try again in a minute."},
                status=503,
            )

        return Response({"detail": f"A new 6-digit code was sent to {user.email}.", "resend_in": 60})


class LoginView(AuthThrottleMixin, APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        ser = LoginSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        user = ser.validated_data["user"]

        update_last_login(None, user)
        refresh = RefreshToken.for_user(user)

        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": LoginUserSerializer(user).data,
            }
        )


#
# class GoogleLoginView(AuthThrottleMixin, generics.GenericAPIView):
#     serializer_class = GoogleLoginSerializer
#     permission_classes = [permissions.AllowAny]
#
#     def post(self, request):
#         from google.auth.transport import requests as google_requests
#         from google.oauth2 import id_token
#
#         ser = self.get_serializer(data=request.data)
#         ser.is_valid(raise_exception=True)
#
#         if not settings.GOOGLE_CLIENT_ID:
#             return Response({"detail": "Google login is not configured."}, status=503)
#
#         try:
#             info = id_token.verify_oauth2_token(
#                 ser.validated_data["credential"],
#                 google_requests.Request(),
#                 settings.GOOGLE_CLIENT_ID,
#             )
#         except ValueError:
#             return Response({"detail": "Invalid Google token."}, status=400)
#
#         if not info.get("email_verified"):
#             return Response({"detail": "Google email is not verified."}, status=400)
#
#         email = info["email"].lower()
#         user = User.objects.filter(email__iexact=email).first()
#
#         if user is None:
#             # New customer: no password (create_user sets an unusable one)
#             user = User.objects.create_user(
#                 email=email,
#                 password=None,
#                 first_name=info.get("given_name") or email.split("@")[0],
#                 last_name=info.get("family_name", ""),
#                 is_email_verified=True,
#             )
#             notify(user, f"Welcome to {settings.SITE_NAME}!", "You signed in with Google.", kind="account")
#         elif not user.is_email_verified:
#             user.is_email_verified = True
#             user.save(update_fields=["is_email_verified"])
#
#         if not user.is_active:
#             return Response({"detail": "This account is disabled."}, status=403)
#
#         update_last_login(None, user)
#         return Response({**tokens_for(user), "user": UserSerializer(user).data})


class LogoutView(generics.GenericAPIView):
    serializer_class = RefreshSerializer
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            RefreshToken(ser.validated_data["refresh"]).blacklist()
        except TokenError:
            pass
        return Response({"detail": "Logged out."})


class MeView(generics.RetrieveUpdateAPIView):
    """GET your profile, PATCH to update it (name, phone, address, avatar...)."""

    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_object(self):
        return self.request.user


class ChangePasswordView(generics.GenericAPIView):
    """Change password; Google users with no password can SET one here."""

    serializer_class = ChangePasswordSerializer
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        request.user.set_password(ser.validated_data["new_password"])
        request.user.save(update_fields=["password", "updated_at"])
        notify(request.user, "Password updated", "Your password was changed.", kind="account", email=True)
        return Response({"detail": "Password updated."})


class PasswordResetRequestView(AuthThrottleMixin, generics.GenericAPIView):
    serializer_class = EmailSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=ser.validated_data["email"], is_active=True).first()
        if user:
            try:
                send_password_reset_email(user)
            except Exception:
                logger.exception("Could not send password reset email to %s", user.email)
        return Response({"detail": "If an account exists for this email, a reset link was sent."})


class PasswordResetConfirmView(AuthThrottleMixin, generics.GenericAPIView):
    serializer_class = PasswordResetConfirmSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data

        try:
            user = User.objects.get(pk=read_reset_uid(data["uid"]))
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            user = None

        if not user or not default_token_generator.check_token(user, data["token"]):
            return Response({"detail": "Reset link is invalid or has expired."}, status=400)

        try:
            password_validation.validate_password(data["new_password"], user)
        except DjangoValidationError as exc:
            return Response({"new_password": list(exc.messages)}, status=400)

        user.set_password(data["new_password"])
        user.is_email_verified = True
        user.save(update_fields=["password", "is_email_verified", "updated_at"])
        return Response({"detail": "Password has been reset. You can log in now."})