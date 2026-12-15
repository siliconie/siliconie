from django.db import models

from siliconie.kernel import new_id


class Trip(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    name = models.CharField(max_length=120, blank=True)
    crew_id = models.UUIDField(null=True, blank=True, db_index=True)
    asset_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=20, default="planned")
    planned_for = models.DateTimeField(null=True, blank=True)
    distance_km = models.FloatField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField()
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "routing_trip"
        indexes = [models.Index(fields=["container_id", "status", "-id"], name="routing_trip_place")]


class Stop(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name="stops")
    position = models.IntegerField()
    kind = models.CharField(max_length=20)
    address = models.JSONField(default=dict)
    subject_type = models.CharField(max_length=80, blank=True)
    subject_ids = models.JSONField(default=list)
    note = models.CharField(max_length=300, blank=True)
    status = models.CharField(max_length=20, default="pending")
    reason = models.CharField(max_length=300, blank=True)
    arrived_at = models.DateTimeField(null=True, blank=True)
    done_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "routing_stop"
        indexes = [models.Index(fields=["subject_type"], name="routing_stop_subject")]
