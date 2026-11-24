from django.conf import settings
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.permissions import IsStaff
from apps.notifications.services import notify

from . import serializers as s
from .emails import send_password_reset_email, send_verification_email
from .tokens import read_reset_uid, read_verify_token

User = get_user_model()


class AuthThrottleMixin:
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


def login_response(user):
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    return Response({**s.tokens_for(user), "user": s.UserSerializer(user).data})


class RegisterView(AuthThrottleMixin, generics.CreateAPIView):
    serializer_class = s.RegisterSerializer
    permission_classes = [permissions.AllowAny]

    def perform_create(self, serializer):
        user = serializer.save()
        send_verification_email(user)
        notify(user, f"Welcome to {settings.SITE_NAME}!", "Explore books, coffee and flowers.", kind="account")

    def create(self, request, *args, **kwargs):
        super().create(request, *args, **kwargs)
        return Response(
            {"detail": "Account created. Check your email to verify your address."}, status=status.HTTP_201_CREATED
        )


class VerifyEmailView(generics.GenericAPIView):
    serializer_class = s.TokenSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            uid, email = read_verify_token(ser.validated_data["token"])
        except signing.SignatureExpired:
            return Response({"detail": "This link has expired. Request a new one."}, status=400)
        except signing.BadSignature:
            return Response({"detail": "Invalid verification link."}, status=400)
        user = User.objects.filter(pk=uid, email=email).first()
        if not user:
            return Response({"detail": "Account not found."}, status=404)
        if not user.is_email_verified:
            user.is_email_verified = True
            user.save(update_fields=["is_email_verified"])
        return login_response(user)


class ResendVerificationView(AuthThrottleMixin, generics.GenericAPIView):
    serializer_class = s.EmailSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = User.objects.filter(email=ser.validated_data["email"].lower(), is_email_verified=False).first()
        if user:
            send_verification_email(user)
        return Response({"detail": "If the account exists and is not verified, a new email was sent."})


class LoginView(AuthThrottleMixin, generics.GenericAPIView):
    serializer_class = s.LoginSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        return login_response(ser.validated_data["user"])


class AdminLoginView(LoginView):
    """CRM login: same as login, but only staff accounts are accepted."""

    serializer_class = s.AdminLoginSerializer


class GoogleLoginView(AuthThrottleMixin, generics.GenericAPIView):
    serializer_class = s.GoogleLoginSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token

        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if not settings.GOOGLE_CLIENT_ID:
            return Response({"detail": "Google login is not configured."}, status=503)
        try:
            info = id_token.verify_oauth2_token(
                ser.validated_data["credential"], google_requests.Request(), settings.GOOGLE_CLIENT_ID
            )
        except ValueError:
            return Response({"detail": "Invalid Google token."}, status=400)
        if not info.get("email_verified"):
            return Response({"detail": "Google email is not verified."}, status=400)
        email = info["email"].lower()
        user, created = User.objects.get_or_create(
            email=email,
            defaults={"full_name": info.get("name", ""), "auth_provider": User.Provider.GOOGLE, "is_email_verified": True},
        )
        if created:
            user.set_unusable_password()
            user.save()
            notify(user, f"Welcome to {settings.SITE_NAME}!", "You signed in with Google.", kind="account")
        elif not user.is_email_verified:
            user.is_email_verified = True
            user.save(update_fields=["is_email_verified"])
        if not user.is_active:
            return Response({"detail": "This account is disabled."}, status=403)
        return login_response(user)


class LogoutView(generics.GenericAPIView):
    serializer_class = s.RefreshSerializer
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
    serializer_class = s.UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_object(self):
        return self.request.user


class ChangePasswordView(generics.GenericAPIView):
    """Change password; Google users with no password can SET one here."""

    serializer_class = s.ChangePasswordSerializer
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        request.user.set_password(ser.validated_data["new_password"])
        request.user.save()
        notify(request.user, "Password updated", "Your password was changed.", kind="account", email=True)
        return login_response(request.user)


class PasswordResetRequestView(AuthThrottleMixin, generics.GenericAPIView):
    serializer_class = s.EmailSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = User.objects.filter(email=ser.validated_data["email"].lower(), is_active=True).first()
        if user:
            send_password_reset_email(user)
        return Response({"detail": "If an account exists for this email, a reset link was sent."})


class PasswordResetConfirmView(AuthThrottleMixin, generics.GenericAPIView):
    serializer_class = s.PasswordResetConfirmSerializer
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        try:
            user = User.objects.get(pk=read_reset_uid(d["uid"]))
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            user = None
        if not user or not default_token_generator.check_token(user, d["token"]):
            return Response({"detail": "Reset link is invalid or has expired."}, status=400)
        password_validation.validate_password(d["new_password"], user)
        user.set_password(d["new_password"])
        user.is_email_verified = True
        user.save()
        return Response({"detail": "Password has been reset. You can log in now."})


# ---- CRM ---------------------------------------------------------------------
class AdminUserListView(generics.ListAPIView):
    serializer_class = s.AdminUserSerializer
    permission_classes = [IsStaff]
    queryset = User.objects.all()
    search_fields = ["email", "full_name", "phone"]
    filterset_fields = ["is_staff", "is_active", "is_email_verified", "auth_provider"]
    ordering_fields = ["date_joined", "last_login", "email"]


class AdminUserDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = s.AdminUserSerializer
    permission_classes = [IsStaff]
    queryset = User.objects.all()
