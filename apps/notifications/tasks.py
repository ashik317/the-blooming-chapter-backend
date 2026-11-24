import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMultiAlternatives

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def send_email_task(self, subject, to, text_body, html_body=None):
    """Send one email. Runs in the Celery worker (or inline when CELERY_TASK_ALWAYS_EAGER=True)."""
    recipients = [to] if isinstance(to, str) else list(to)
    try:
        msg = EmailMultiAlternatives(subject, text_body, settings.DEFAULT_FROM_EMAIL, recipients)
        if html_body:
            msg.attach_alternative(html_body, "text/html")
        msg.send()
    except Exception as exc:  # network / SMTP errors: retry
        logger.exception("Email to %s failed", recipients)
        raise self.retry(exc=exc)
