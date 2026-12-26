from django.db import models

from siliconie.kernel import new_id


class Ward(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=12, default="general")
    sex = models.CharField(max_length=6, default="any")
    nightly = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="TZS")
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "wards_ward"


class Bed(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    ward_id = models.UUIDField(db_index=True)
    label = models.CharField(max_length=20)
    status = models.CharField(max_length=8, default="free")
    admission_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "wards_bed"
        constraints = [models.UniqueConstraint(fields=["ward_id", "label"], name="wards_bed_label_once")]


class Admission(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=20)
    visit_id = models.UUIDField(db_index=True)
    patient_id = models.UUIDField(db_index=True)
    ward_id = models.UUIDField(db_index=True)
    bed_id = models.UUIDField()
    reason = models.CharField(max_length=300, blank=True, default="")
    consultant_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=10, default="admitted")
    moves = models.JSONField(default=list)
    admitted_by = models.UUIDField(null=True, blank=True)
    admitted_at = models.DateTimeField(null=True)
    discharged_by = models.UUIDField(null=True, blank=True)
    discharged_at = models.DateTimeField(null=True, blank=True)
    outcome = models.CharField(max_length=10, blank=True, default="")
    summary = models.TextField(blank=True, default="")
    cancel_reason = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        db_table = "wards_admission"
        indexes = [models.Index(fields=["container_id", "status"], name="wards_admission_status")]


class Round(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    admission_id = models.UUIDField(db_index=True)
    note = models.TextField()
    plan = models.TextField(blank=True, default="")
    by = models.UUIDField(null=True, blank=True)
    at = models.DateTimeField(null=True)

    class Meta:
        db_table = "wards_round"


class Counter(models.Model):
    container_id = models.UUIDField()
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "wards_counter"
        constraints = [models.UniqueConstraint(fields=["container_id", "year"], name="wards_counter_once")]
