"""Signed links for email verification and password reset (no extra DB tables)."""
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

VERIFY_SALT = "bloomingchapter.email-verify"


def make_verify_token(user):
    return signing.dumps({"uid": user.pk, "email": user.email}, salt=VERIFY_SALT)


def read_verify_token(token):
    """Return (uid, email) or raise signing.BadSignature / SignatureExpired."""
    data = signing.loads(token, salt=VERIFY_SALT, max_age=settings.EMAIL_VERIFY_MAX_AGE)
    return data["uid"], data["email"]


def make_reset_pair(user):
    return urlsafe_base64_encode(force_bytes(user.pk)), default_token_generator.make_token(user)


def read_reset_uid(uidb64):
    return force_str(urlsafe_base64_decode(uidb64))
