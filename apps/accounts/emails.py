import secrets
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.utils import timezone

from apps.notifications.services import send_email
from .models import PendingRegistration
from .tokens import make_reset_pair


def send_verification_code_email(user, code, minutes):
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


def send_pending_code(pending: PendingRegistration):
    """Create a new 6-digit code for a pending sign-up and email it."""
    code = f"{secrets.randbelow(1_000_000):06d}"
    minutes = int(PendingRegistration.CODE_TTL.total_seconds() // 60)

    pending.code_hash = make_password(code)
    pending.attempts = 0
    pending.expires_at = timezone.now() + PendingRegistration.CODE_TTL
    pending.save(update_fields=["code_hash", "attempts", "expires_at", "updated_at"])

    name = pending.data.get("first_name") or pending.email.split("@")[0]
    url = f"{settings.FRONTEND_URL}/verify-email?{urlencode({'email': pending.email})}"
    send_email(
        pending.email,
        f"Your verification code: {code}",
        f"Hi {name},\nWelcome to {settings.SITE_NAME}! "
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