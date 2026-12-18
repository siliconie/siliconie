from django.db import models

from siliconie.kernel import new_id

MONEY = {"max_digits": 18, "decimal_places": 2}


class Promotion(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=10)
    benefit = models.CharField(max_length=16)
    name = models.CharField(max_length=80, blank=True, default="")
    code = models.CharField(max_length=24, blank=True, default="")
    value = models.DecimalField(**MONEY, default=0)
    bundle_quantity = models.PositiveIntegerField(default=0)
    bundle_price = models.DecimalField(**MONEY, default=0)
    scope = models.CharField(max_length=12, default="all")
    targets = models.JSONField(default=list, blank=True)
    currency = models.CharField(max_length=3, blank=True, default="")
    min_subtotal = models.DecimalField(**MONEY, default=0)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    max_uses = models.PositiveIntegerField(null=True, blank=True)
    max_per_person = models.PositiveIntegerField(null=True, blank=True)
    uses = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)
    created_by = models.UUIDField()
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "promotions_promotion"
        constraints = [models.UniqueConstraint(fields=["container_id", "code"], condition=~models.Q(code=""),
                                               name="promotions_one_code_per_place")]


class Redemption(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    promotion_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField()
    reference = models.CharField(max_length=120, db_index=True)
    amount = models.DecimalField(**MONEY, default=0)
    person = models.UUIDField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=10, default="held")
    at = models.DateTimeField(null=True)
    released_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "promotions_redemption"
