from django.db import models

from siliconie.kernel import new_id


class Prescription(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=20)
    visit_id = models.UUIDField(db_index=True)
    patient_id = models.UUIDField(db_index=True)
    prescriber_id = models.UUIDField()
    items = models.JSONField(default=list)
    status = models.CharField(max_length=16, default="issued", db_index=True)
    allergy_override = models.CharField(max_length=500, blank=True, default="")
    note = models.CharField(max_length=1000, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    dispensings = models.JSONField(default=list)
    reason = models.CharField(max_length=500, blank=True, default="")
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "prescribing_prescription"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="prescribing_number_once")]


class Counter(models.Model):
    container_id = models.UUIDField()
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "prescribing_counter"
        constraints = [models.UniqueConstraint(fields=["container_id", "year"], name="prescribing_counter_once")]
