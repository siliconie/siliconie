from django.db import models

from siliconie.kernel import new_id

MONEY = {"max_digits": 18, "decimal_places": 2}


class Program(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(unique=True)
    percent = models.DecimalField(max_digits=5, decimal_places=2)
    window_days = models.PositiveIntegerField(default=30)
    hold_days = models.PositiveIntegerField(default=14)
    open = models.BooleanField(default=True)
    terms = models.TextField(blank=True, default="")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)
    on_fees = models.BooleanField(default=False)
    earn_days = models.PositiveIntegerField(default=365)
    to_wallet = models.BooleanField(default=False)

    class Meta:
        db_table = "affiliates_program"


class Affiliate(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person = models.UUIDField(null=True, blank=True, db_index=True)
    code = models.CharField(max_length=24, unique=True)
    status = models.CharField(max_length=10)
    percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    payout_note = models.CharField(max_length=200, blank=True, default="")
    clicks = models.PositiveIntegerField(default=0)
    joined_at = models.DateTimeField(null=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "affiliates_affiliate"
        constraints = [models.UniqueConstraint(fields=["container_id", "person"],
                                               condition=models.Q(person__isnull=False),
                                               name="affiliates_once_per_place")]


class Referral(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    buyer = models.UUIDField(db_index=True)
    affiliate_id = models.UUIDField(db_index=True)
    at = models.DateTimeField()
    expires_at = models.DateTimeField()
    subject = models.CharField(max_length=8, default="person")

    class Meta:
        db_table = "affiliates_referral"
        constraints = [models.UniqueConstraint(fields=["container_id", "buyer"], name="affiliates_one_referral")]


class Commission(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    affiliate_id = models.UUIDField(db_index=True)
    order_id = models.UUIDField(db_index=True)
    order_number = models.CharField(max_length=40, blank=True, default="")
    currency = models.CharField(max_length=3)
    base = models.DecimalField(**MONEY)
    percent = models.DecimalField(max_digits=5, decimal_places=2)
    amount = models.DecimalField(**MONEY)
    buyer = models.UUIDField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=10)
    adjustment = models.BooleanField(default=False)
    note = models.CharField(max_length=300, blank=True, default="")
    matures_at = models.DateTimeField(null=True, blank=True)
    payout_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    source = models.CharField(max_length=8, default="order")
    business = models.UUIDField(null=True, blank=True, db_index=True)

    class Meta:
        db_table = "affiliates_commission"
        constraints = [models.UniqueConstraint(fields=["order_id"], condition=models.Q(adjustment=False),
                                               name="affiliates_one_commission_per_order")]


class Payout(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    affiliate_id = models.UUIDField(db_index=True)
    currency = models.CharField(max_length=3)
    amount = models.DecimalField(**MONEY)
    method = models.CharField(max_length=16)
    reference = models.CharField(max_length=120, blank=True, default="")
    note = models.CharField(max_length=300, blank=True, default="")
    commissions = models.JSONField(default=list)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "affiliates_payout"
