from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.views import (
    RegisterView,
    VerifyEmailView,
    ResendVerificationView,
    LoginView
)

urlpatterns = [
    path(
        "register/",
        RegisterView.as_view(),
        name="register"
    ),
    path(
        "login/",
        LoginView.as_view(),
        name="login"
    ),
    path(
        "verify-email/",
        VerifyEmailView.as_view(),
        name="verify-email"
    ),
    path(
        "resend-verification/",
        ResendVerificationView.as_view(),
        name="resend-verification"
    ),
    # path("google/", GoogleLoginView.as_view(), name="google-login"),
    # path("admin/login/", AdminLoginView.as_view(), name="admin-login"),
    # path("google/", GoogleLoginView.as_view(), name="google-login"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    # path("logout/", LogoutView.as_view(), name="logout"),
    # path("me/", MeView.as_view(), name="me"),
    # path("password/change/", ChangePasswordView.as_view(), name="password-change"),
    # path("password/reset/", PasswordResetRequestView.as_view(), name="password-reset"),
    # path("password/reset/confirm/", PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
]
