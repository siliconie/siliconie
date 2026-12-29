from django.db import models

from siliconie.kernel import new_id

MONEY = {"max_digits": 30, "decimal_places": 2}


class Bill(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=200)
    reference = models.CharField(max_length=60, blank=True, default="")
    currency = models.CharField(max_length=3)
    notes = models.TextField(blank=True, default="")
    subject_type = models.CharField(max_length=100, blank=True, default="")
    subject_id = models.CharField(max_length=100, blank=True, default="")
    status = models.CharField(max_length=10)
    versions = models.PositiveIntegerField(default=0)
    show_workings = models.BooleanField(default=False)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "boq_bill"
        indexes = [models.Index(fields=["container_id", "subject_type", "subject_id"], name="boq_bill_subject")]


class Line(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    bill_id = models.UUIDField(db_index=True)
    parent_id = models.UUIDField(null=True, blank=True)
    position = models.PositiveIntegerField(default=0)
    kind = models.CharField(max_length=10)
    title = models.CharField(max_length=2000)
    description = models.TextField(blank=True, default="")
    unit = models.CharField(max_length=40, blank=True, default="")
    quantity = models.DecimalField(max_digits=16, decimal_places=4, null=True, blank=True)
    rate = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    provisional = models.BooleanField(default=False)
    specs = models.JSONField(default=list)
    code = models.CharField(max_length=40, blank=True, default="")
    origin = models.CharField(max_length=200, blank=True, default="")
    workings = models.JSONField(default=list)

    class Meta:
        db_table = "boq_line"


class Version(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    bill_id = models.UUIDField()
    container_id = models.UUIDField(db_index=True)
    number = models.PositiveIntegerField()
    currency = models.CharField(max_length=3)
    total = models.DecimalField(**MONEY, null=True, blank=True)
    lines = models.JSONField(default=list)
    note = models.CharField(max_length=1000, blank=True, default="")
    show_workings = models.BooleanField(default=False)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "boq_version"
        constraints = [models.UniqueConstraint(fields=["bill_id", "number"], name="boq_version_number")]


class Offer(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    version_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField(db_index=True)
    subject_type = models.CharField(max_length=100)
    subject_id = models.CharField(max_length=100)
    lines = models.JSONField(default=list)
    status = models.CharField(max_length=10)
    total = models.DecimalField(**MONEY)
    complete = models.BooleanField(default=False)
    revision = models.PositiveIntegerField(default=1)
    revises = models.UUIDField(null=True, blank=True, unique=True)
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(null=True)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "boq_offer"


class Measurement(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    bill_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField(db_index=True)
    version_id = models.UUIDField()
    offer_id = models.UUIDField(null=True, blank=True)
    number = models.PositiveIntegerField()
    quantities = models.JSONField(default=dict)
    status = models.CharField(max_length=10)
    value = models.DecimalField(**MONEY)
    previous = models.DecimalField(**MONEY)
    measured_on = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=2000, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "boq_measurement"
        constraints = [models.UniqueConstraint(fields=["bill_id", "offer_id", "number"], nulls_distinct=False,
                                               name="boq_measurement_number")]
