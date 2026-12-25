from django.db import models

from siliconie.kernel import new_id


class Test(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=120)
    sample = models.CharField(max_length=10, default="blood")
    kind = models.CharField(max_length=6, default="number")
    unit = models.CharField(max_length=20, blank=True, default="")
    low = models.FloatField(null=True, blank=True)
    high = models.FloatField(null=True, blank=True)
    critical_low = models.FloatField(null=True, blank=True)
    critical_high = models.FloatField(null=True, blank=True)
    answers = models.JSONField(default=list)
    abnormal = models.JSONField(default=list)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "labs_test"
        constraints = [models.UniqueConstraint(fields=["container_id", "code"], name="labs_code_once")]


class Order(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=20)
    visit_id = models.UUIDField(db_index=True)
    patient_id = models.UUIDField(db_index=True)
    ordered_by = models.UUIDField()
    items = models.JSONField(default=list)
    status = models.CharField(max_length=10, default="ordered", db_index=True)
    urgent = models.BooleanField(default=False)
    note = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    sample_number = models.CharField(max_length=40, blank=True, default="")
    collected_by = models.UUIDField(null=True, blank=True)
    collected_at = models.DateTimeField(null=True, blank=True)
    resulted_by = models.UUIDField(null=True, blank=True)
    resulted_at = models.DateTimeField(null=True, blank=True)
    released_by = models.UUIDField(null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        db_table = "labs_order"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="labs_number_once")]


class Counter(models.Model):
    container_id = models.UUIDField()
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "labs_counter"
        constraints = [models.UniqueConstraint(fields=["container_id", "year"], name="labs_counter_once")]
