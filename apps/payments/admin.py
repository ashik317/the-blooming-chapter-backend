from django.contrib import admin

from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ["tran_id", "order", "provider", "amount", "status", "gateway_trx_id", "created_at"]
    list_filter = ["provider", "status"]
    search_fields = ["tran_id", "gateway_ref", "gateway_trx_id", "order__order_number"]
    readonly_fields = ["raw_response"]
