from django.db import models
from django.db.models import Q


def money(**extra):
    return models.DecimalField(max_digits=18, decimal_places=2, **extra)


class Sale(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    container_id = models.UUIDField()
    number = models.PositiveBigIntegerField()
    reference = models.CharField(max_length=64)
    method = models.CharField(max_length=20)
    status = models.CharField(max_length=10)
    lines = models.JSONField(default=list)
    total = money()
    currency = models.CharField(max_length=3)
    tendered = money(null=True, blank=True)
    change = money(null=True, blank=True)
    customer_id = models.UUIDField(null=True, blank=True)
    payment_id = models.UUIDField(null=True, blank=True, unique=True)
    refund_id = models.UUIDField(null=True, blank=True)
    entry_id = models.UUIDField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True, default="")
    failure = models.CharField(max_length=300, blank=True, default="")
    void_reason = models.CharField(max_length=300, blank=True, default="")
    sold_at = models.DateTimeField()
    created_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField()
    voided_by = models.UUIDField(null=True, blank=True, db_index=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(null=True, blank=True)
    extra = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "pos_sale"
        indexes = [
            models.Index(fields=["container_id", "id"], name="pos_sale_place"),
            models.Index(fields=["container_id", "sold_at"], name="pos_sale_when",
                         condition=Q(status__in=["done", "voided"])),
        ]
        constraints = [
            models.UniqueConstraint(fields=["container_id", "reference"], name="pos_sale_reference"),
            models.UniqueConstraint(fields=["container_id", "number"], name="pos_sale_number"),
        ]
