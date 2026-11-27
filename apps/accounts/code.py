"""
6-digit email verification codes (the email itself is in emails.py).

    send_verification_code(user)       -> creates a new code and emails it
    check_verification_code(user, code) -> marks the user verified if the code is right

Rules: code expires after EMAIL_VERIFY_CODE_MINUTES (default 10), max
EMAIL_VERIFY_MAX_ATTEMPTS wrong tries (default 5), a new code can be requested
once every EMAIL_VERIFY_RESEND_SECONDS (default 60). Sending a new code
cancels the old ones.
"""

import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .emails import send_verification_code_email
from .models import EmailVerificationCode

CODE_MINUTES = getattr(settings, "EMAIL_VERIFY_CODE_MINUTES", 10)
MAX_ATTEMPTS = getattr(settings, "EMAIL_VERIFY_MAX_ATTEMPTS", 5)
RESEND_SECONDS = getattr(settings, "EMAIL_VERIFY_RESEND_SECONDS", 60)


class CodeError(Exception):
    """Raised with a user-friendly message when a code can't be sent or accepted."""


def _hash(code: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), code.encode(), hashlib.sha256).hexdigest()


def send_verification_code(user, *, enforce_cooldown=True):
    now = timezone.now()

    if enforce_cooldown:
        last = user.email_verification_codes.order_by("-created_at").first()
        if last and (now - last.created_at).total_seconds() < RESEND_SECONDS:
            wait = RESEND_SECONDS - int((now - last.created_at).total_seconds())
            raise CodeError(f"Please wait {wait} seconds before requesting a new code.")

    # Cancel any older codes so only the newest one works
    user.email_verification_codes.filter(is_used=False).update(is_used=True)

    code = f"{secrets.randbelow(1_000_000):06d}"
    EmailVerificationCode.objects.create(
        user=user,
        code_hash=_hash(code),
        expires_at=now + timedelta(minutes=CODE_MINUTES),
    )
    send_verification_code_email(user, code, CODE_MINUTES)


def check_verification_code(user, code: str):
    record = (
        user.email_verification_codes.filter(is_used=False, expires_at__gt=timezone.now())
        .order_by("-created_at")
        .first()
    )
    if record is None:
        raise CodeError("This code has expired. Please request a new one.")

    if record.attempts >= MAX_ATTEMPTS:
        record.is_used = True
        record.save(update_fields=["is_used"])
        raise CodeError("Too many wrong attempts. Please request a new code.")

    if not hmac.compare_digest(record.code_hash, _hash(code.strip())):
        record.attempts += 1
        record.save(update_fields=["attempts"])
        left = MAX_ATTEMPTS - record.attempts
        if left <= 0:
            raise CodeError("Too many wrong attempts. Please request a new code.")
        raise CodeError(f"Wrong code. {left} attempt{'s' if left != 1 else ''} left.")

    record.is_used = True
    record.save(update_fields=["is_used"])
    user.is_email_verified = True
    user.save(update_fields=["is_email_verified", "updated_at"])