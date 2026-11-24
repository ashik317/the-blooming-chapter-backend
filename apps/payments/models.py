import secrets

from django.db import models

from apps.core.models import TimeStampedModel


class Payment(TimeStampedModel):
    class Provider(models.TextChoices):
        SSLCOMMERZ = "sslcommerz", "SSLCommerz (cards, bKash, Nagad, banks)"
        BKASH = "bkash", "bKash"

    class Status(models.TextChoices):
        INITIATED = "initiated", "Initiated"
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="payments")
    provider = models.CharField(max_length=20, choices=Provider.choices)
    tran_id = models.CharField(max_length=60, unique=True, editable=False, help_text="Our transaction id")
    gateway_ref = models.CharField(max_length=120, blank=True, db_index=True, help_text="val_id / bKash paymentID")
    gateway_trx_id = models.CharField(max_length=120, blank=True, help_text="Bank / bKash trxID")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=5, default="BDT")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.INITIATED)
    raw_response = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.provider} {self.tran_id} {self.status}"

    def save(self, *args, **kwargs):
        if not self.tran_id:
            self.tran_id = f"{self.order.order_number}-{secrets.token_hex(4).upper()}"
        super().save(*args, **kwargs)
