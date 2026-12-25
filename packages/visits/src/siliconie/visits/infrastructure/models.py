from django.db import models

from siliconie.kernel import new_id


class Visit(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=20)
    patient_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=12, default="outpatient")
    status = models.CharField(max_length=10, default="waiting", db_index=True)
    priority = models.CharField(max_length=10, default="standard")
    complaint = models.CharField(max_length=500, blank=True, default="")
    booking_id = models.UUIDField(null=True, blank=True)
    arrived_at = models.DateTimeField(null=True)
    started_by = models.UUIDField(null=True, blank=True)
    vitals = models.JSONField(default=dict)
    flags = models.JSONField(default=list)
    triaged_by = models.UUIDField(null=True, blank=True)
    triaged_at = models.DateTimeField(null=True, blank=True)
    clinician_id = models.UUIDField(null=True, blank=True)
    seen_at = models.DateTimeField(null=True, blank=True)
    history = models.TextField(blank=True, default="")
    examination = models.TextField(blank=True, default="")
    plan = models.TextField(blank=True, default="")
    diagnoses = models.JSONField(default=list)
    addenda = models.JSONField(default=list)
    outcome = models.CharField(max_length=10, blank=True, default="")
    outcome_note = models.CharField(max_length=1000, blank=True, default="")
    closed_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        db_table = "visits_visit"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="visits_number_once")]


class Counter(models.Model):
    """The last visit number given at each place in each year."""

    container_id = models.UUIDField()
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "visits_counter"
        constraints = [models.UniqueConstraint(fields=["container_id", "year"], name="visits_counter_once")]
