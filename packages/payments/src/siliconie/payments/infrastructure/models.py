from django.db import models

from siliconie.kernel.ids import new_id


class Payment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    kind = models.CharField(max_length=10)
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    currency = models.CharField(max_length=3)
    method = models.CharField(max_length=20)
    account = models.CharField(max_length=40)
    network = models.CharField(max_length=30, blank=True, default="")
    account_name = models.CharField(max_length=100, blank=True, default="")
    provider = models.CharField(max_length=60)
    provider_ref = models.CharField(max_length=100, blank=True, default="")
    status = models.CharField(max_length=10)
    purpose = models.CharField(max_length=100, blank=True, default="")
    reference = models.CharField(max_length=100, blank=True, default="")
    description = models.CharField(max_length=200, blank=True, default="")
    refund_of = models.UUIDField(null=True, blank=True)
    refunded = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    person = models.UUIDField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True)
    detail = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    settled_at = models.DateTimeField(null=True, blank=True)
    check_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "payments_payment"
        indexes = [
            models.Index(fields=["container_id", "-id"], name="payments_place"),
            models.Index(fields=["provider", "provider_ref"], name="payments_provider_ref"),
            models.Index(fields=["refund_of"], name="payments_refund_of"),
            models.Index(fields=["container_id", "purpose", "reference"], name="payments_purpose"),
            models.Index(fields=["person"], name="payments_person"),
        ]
