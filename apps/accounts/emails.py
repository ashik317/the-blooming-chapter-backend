from django.conf import settings

from apps.notifications.services import send_email

from .tokens import make_reset_pair, make_verify_token


def send_verification_email(user):
    url = f"{settings.FRONTEND_URL}/verify-email?token={make_verify_token(user)}"
    send_email(
        user.email,
        "Verify your email",
        f"Hi {user.display_name},\nWelcome to {settings.SITE_NAME}! Please confirm your email address. "
        "The link is valid for 3 days.",
        "Verify email",
        url,
    )


def send_password_reset_email(user):
    uid, token = make_reset_pair(user)
    url = f"{settings.FRONTEND_URL}/reset-password?uid={uid}&token={token}"
    send_email(
        user.email,
        "Reset your password",
        f"Hi {user.display_name},\nWe received a request to reset your password. "
        "If it wasn't you, ignore this email.",
        "Reset password",
        url,
    )
