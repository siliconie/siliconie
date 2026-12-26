from django.db import models

from siliconie.kernel import new_id


class Pregnancy(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=20)
    patient_id = models.UUIDField(db_index=True)
    lmp = models.DateField(null=True, blank=True)
    edd = models.DateField(null=True, blank=True)
    gravida = models.PositiveSmallIntegerField(default=1)
    para = models.PositiveSmallIntegerField(default=0)
    risks = models.JSONField(default=list)
    status = models.CharField(max_length=10, default="ongoing")
    opened_by = models.UUIDField(null=True, blank=True)
    opened_at = models.DateTimeField(null=True)
    delivery = models.JSONField(default=dict)
    ending = models.CharField(max_length=12, blank=True, default="")
    ended_on = models.DateField(null=True, blank=True)
    ending_note = models.TextField(blank=True, default="")

    class Meta:
        db_table = "maternity_pregnancy"
        indexes = [models.Index(fields=["container_id", "status"], name="maternity_pregnancy_status")]


class Contact(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    pregnancy_id = models.UUIDField(db_index=True)
    on = models.DateField()
    weeks = models.PositiveSmallIntegerField(null=True, blank=True)
    weight_kg = models.FloatField(null=True, blank=True)
    systolic = models.PositiveSmallIntegerField(null=True, blank=True)
    diastolic = models.PositiveSmallIntegerField(null=True, blank=True)
    fundal_height_cm = models.PositiveSmallIntegerField(null=True, blank=True)
    fetal_heart_rate = models.PositiveSmallIntegerField(null=True, blank=True)
    presentation = models.CharField(max_length=10, default="unknown")
    flags = models.JSONField(default=list)
    notes = models.TextField(blank=True, default="")
    next_due = models.DateField(null=True, blank=True)
    by = models.UUIDField(null=True, blank=True)
    at = models.DateTimeField(null=True)

    class Meta:
        db_table = "maternity_contact"


class Counter(models.Model):
    container_id = models.UUIDField()
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "maternity_counter"
        constraints = [models.UniqueConstraint(fields=["container_id", "year"], name="maternity_counter_once")]
