from django.db import models

from siliconie.kernel import new_id


class Incident(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=20)
    kind = models.CharField(max_length=24)
    severity = models.CharField(max_length=10)
    happened_at = models.DateTimeField(db_index=True)
    location = models.CharField(max_length=200)
    description = models.TextField()
    immediate_action = models.TextField(blank=True, default="")
    about = models.JSONField(default=dict)
    people = models.JSONField(default=list)
    photos = models.JSONField(default=list)
    reported_by = models.UUIDField(null=True, blank=True, db_index=True)
    reported_at = models.DateTimeField(null=True)
    status = models.CharField(max_length=14, default="reported", db_index=True)
    lead_id = models.UUIDField(null=True, blank=True)
    findings = models.TextField(blank=True, default="")
    root_cause = models.CharField(max_length=14, blank=True, default="")
    causes = models.TextField(blank=True, default="")
    actions = models.JSONField(default=list)
    reportable = models.BooleanField(default=False)
    authority = models.CharField(max_length=160, blank=True, default="")
    authority_reference = models.CharField(max_length=80, blank=True, default="")
    authority_reported_on = models.DateField(null=True, blank=True)
    closed_by = models.UUIDField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "incidents_incident"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="incidents_one_number")]


class Counter(models.Model):
    container_id = models.UUIDField()
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "incidents_counter"
        constraints = [models.UniqueConstraint(fields=["container_id", "year"], name="incidents_one_counter")]
