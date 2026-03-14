from django.db import models
from django.conf import settings
from properties.models import Unit

class Payment(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        SUCCESS = 'SUCCESS', 'Success'
        FAILED = 'FAILED', 'Failed'

    tenant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='payments')
    unit = models.ForeignKey(Unit, on_delete=models.SET_NULL, null=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    phone_number = models.CharField(max_length=15, help_text="M-Pesa number (e.g., 254712345678)")
    transaction_id = models.CharField(max_length=100, blank=True, null=True, unique=True, help_text="MpesaReceiptNumber from callback")
    checkout_request_id = models.CharField(max_length=100, blank=True, null=True, unique=True, help_text="CheckoutRequestID from STK Push")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Payment of {self.amount} by {self.tenant.username} - {self.status}"
