from django.db import models

from siliconie.kernel import new_id


class Fund(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=20, blank=True, default="")
    category = models.CharField(max_length=20, default="offering")
    description = models.TextField(blank=True, default="")
    online = models.BooleanField(default=True)
    on_statements = models.BooleanField(default=True)
    sort_order = models.IntegerField(default=0)
    status = models.CharField(max_length=10, default="active")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "giving_fund"


class Gift(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    fund_id = models.UUIDField(db_index=True)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    currency = models.CharField(max_length=3, default="TZS")
    given_on = models.DateField()
    method = models.CharField(max_length=15)
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    donor_name = models.CharField(max_length=120, blank=True, default="")
    anonymous = models.BooleanField(default=False)
    pledge_id = models.UUIDField(null=True, blank=True, db_index=True)
    reference = models.CharField(max_length=100, blank=True, default="")
    note = models.CharField(max_length=500, blank=True, default="")
    status = models.CharField(max_length=10, db_index=True)
    receipt_number = models.CharField(max_length=30, blank=True, default="")
    payment_id = models.UUIDField(null=True, blank=True)
    sheet_id = models.UUIDField(null=True, blank=True, db_index=True)
    recorded_by = models.UUIDField(null=True, blank=True)
    recorded_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.UUIDField(null=True, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "giving_gift"
        indexes = [models.Index(fields=["container_id", "given_on"], name="giving_gift_place_day")]


class Pledge(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    fund_id = models.UUIDField()
    total = models.DecimalField(max_digits=16, decimal_places=2)
    currency = models.CharField(max_length=3, default="TZS")
    starts_on = models.DateField()
    frequency = models.CharField(max_length=10, default="one_time")
    instalment = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    ends_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, default="active")
    note = models.CharField(max_length=500, blank=True, default="")
    fulfilled_on = models.DateField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "giving_pledge"


class Statement(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=30)
    year = models.PositiveIntegerField()
    currency = models.CharField(max_length=3, default="TZS")
    total = models.DecimalField(max_digits=16, decimal_places=2)
    lines = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, default="issued")
    issued_by = models.UUIDField(null=True, blank=True)
    issued_at = models.DateTimeField(null=True)
    void_reason = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        db_table = "giving_statement"


class Counter(models.Model):
    container_id = models.UUIDField()
    kind = models.CharField(max_length=10)
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "giving_counter"
        constraints = [models.UniqueConstraint(fields=["container_id", "kind", "year"], name="giving_counter_once")]
