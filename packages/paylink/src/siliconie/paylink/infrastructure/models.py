from django.db import models

from siliconie.kernel.ids import new_id


class Link(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    slug = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    currency = models.CharField(max_length=3)
    amount_type = models.CharField(max_length=10, default="fixed")
    amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    min_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    max_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    active = models.BooleanField(default=True)
    max_uses = models.PositiveIntegerField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    use_count = models.PositiveIntegerField(default=0)
    collected = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "paylink_link"
        indexes = [models.Index(fields=["container_id", "-id"], name="paylink_link_place")]


class LinkPayment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    link_id = models.UUIDField()
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=10, default="pending")
    payment_id = models.UUIDField(null=True, blank=True)
    payer_name = models.CharField(max_length=100, blank=True, default="")
    detail = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "paylink_payment"
        indexes = [models.Index(fields=["container_id", "-id"], name="paylink_payment_place"),
                   models.Index(fields=["link_id", "-id"], name="paylink_payment_link")]
