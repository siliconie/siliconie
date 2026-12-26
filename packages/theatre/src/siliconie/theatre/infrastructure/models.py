from django.db import models

from siliconie.kernel import new_id


class Room(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=80)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "theatre_room"


class Operation(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=20)
    visit_id = models.UUIDField(db_index=True)
    patient_id = models.UUIDField(db_index=True)
    room_id = models.UUIDField(db_index=True)
    procedure = models.CharField(max_length=200)
    code = models.CharField(max_length=20, blank=True, default="")
    urgency = models.CharField(max_length=10, default="elective")
    scheduled_at = models.DateTimeField(null=True)
    minutes = models.PositiveIntegerField(default=60)
    surgeon_id = models.UUIDField(null=True, blank=True)
    anaesthetist_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=12, default="booked")
    checks = models.JSONField(default=dict)
    booked_by = models.UUIDField(null=True, blank=True)
    booked_at = models.DateTimeField(null=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    record = models.JSONField(default=dict)
    addenda = models.JSONField(default=list)
    cancel_reason = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        db_table = "theatre_operation"
        indexes = [models.Index(fields=["container_id", "scheduled_at"], name="theatre_operation_when")]


class Counter(models.Model):
    container_id = models.UUIDField()
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "theatre_counter"
        constraints = [models.UniqueConstraint(fields=["container_id", "year"], name="theatre_counter_once")]
