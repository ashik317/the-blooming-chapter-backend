"""One place for every outgoing message: in-app notifications and emails."""
from html import escape

from django.conf import settings

from .models import Notification
from .tasks import send_email_task


def _html(title, body, button_text=None, button_url=None):
    button = ""
    if button_url:
        button = (
            f'<p style="margin:28px 0"><a href="{escape(button_url)}" style="background:#2E4A3B;color:#fff;'
            f'padding:12px 22px;border-radius:6px;text-decoration:none;font-weight:bold">{escape(button_text or "Open")}</a></p>'
        )
    paragraphs = "".join(f"<p>{escape(line)}</p>" for line in body.split("\n") if line.strip())
    return (
        '<div style="font-family:Arial,sans-serif;max-width:560px;margin:auto;padding:24px;color:#22312A">'
        f'<h2 style="color:#2E4A3B">{escape(settings.SITE_NAME)}</h2><h3>{escape(title)}</h3>{paragraphs}{button}'
        '<p style="color:#888;font-size:12px">Books · Coffee · Flowers</p></div>'
    )


def send_email(to, subject, body, button_text=None, button_url=None):
    if not to:
        return
    text = body + (f"\n\n{button_text}: {button_url}" if button_url else "")
    send_email_task.delay(f"{settings.SITE_NAME} – {subject}", to, text, _html(subject, body, button_text, button_url))


def notify(user, title, message="", kind=Notification.Kind.SYSTEM, link="", email=False):
    """Create an in-app notification and optionally email the same message."""
    note = Notification.objects.create(user=user, title=title, message=message, kind=kind, link=link)
    if email and user.email:
        send_email(user.email, title, message, "View details", f"{settings.FRONTEND_URL}{link}" if link else None)
    return note


def notify_staff(title, message="", kind=Notification.Kind.SYSTEM, link=""):
    from django.contrib.auth import get_user_model

    for staff in get_user_model().objects.filter(is_staff=True, is_active=True):
        Notification.objects.create(user=staff, title=title, message=message, kind=kind, link=link)
    if settings.SHOP_ADMIN_EMAIL:
        send_email(settings.SHOP_ADMIN_EMAIL, title, message)
