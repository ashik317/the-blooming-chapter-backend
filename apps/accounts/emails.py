from urllib.parse import urlencode
from django.conf import settings
from apps.notifications.services import send_email
from .tokens import make_reset_pair


def send_verification_code_email(user, code, minutes):
    # Button opens the code page with the email already filled in
    url = f"{settings.FRONTEND_URL}/verify-email?{urlencode({'email': user.email})}"
    send_email(
        user.email,
        f"Your verification code: {code}",
        f"Hi {user.display_name},\nWelcome to {settings.SITE_NAME}! "
        f"Your verification code is: {code}\n"
        f"Enter it to confirm your email address. The code expires in {minutes} minutes. "
        "If you didn't sign up, you can ignore this email.",
        "Enter code",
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