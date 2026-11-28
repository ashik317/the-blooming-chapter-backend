import logging
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.models import update_last_login
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.generics import ListCreateAPIView
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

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


class RegisterView(AuthThrottleMixin, ListCreateAPIView):
    queryset = User.objects.all().order_by("-created_at")
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {"detail": serializer.detail},
            status=status.HTTP_201_CREATED
        )


class VerifyEmailView(AuthThrottleMixin, APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        ser = VerifyEmailCodeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        return Response(ser.verify(request))


class ResendVerificationView(AuthThrottleMixin, APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        ser = EmailSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        return Response(ser.resend())


class LoginView(AuthThrottleMixin, APIView):
    permission_classes = [AllowAny]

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


class LogoutView(APIView):
    serializer_class = RefreshSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            RefreshToken(ser.validated_data["refresh"]).blacklist()
        except TokenError:
            pass
        return Response({"detail": "Logged out."})


class MeView(APIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_object(self):
        return self.request.user


class ChangePasswordView(APIView):
    serializer_class = ChangePasswordSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        request.user.set_password(ser.validated_data["new_password"])
        request.user.save(update_fields=["password", "updated_at"])
        notify(request.user, "Password updated", "Your password was changed.", kind="account", email=True)
        return Response({"detail": "Password updated."})


class PasswordResetRequestView(AuthThrottleMixin, APIView):
    serializer_class = EmailSerializer
    permission_classes = [AllowAny]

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


class PasswordResetConfirmView(AuthThrottleMixin, APIView):
    serializer_class = PasswordResetConfirmSerializer
    permission_classes = [AllowAny]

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