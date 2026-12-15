from django.db import models

from siliconie.kernel import new_id


class Timetable(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    service = models.CharField(max_length=80)
    name = models.CharField(max_length=120)
    origin = models.JSONField(default=dict)
    destination = models.JSONField(default=dict)
    weekdays = models.JSONField(default=list)
    times = models.JSONField(default=list)
    time_zone = models.CharField(max_length=60, default="Africa/Dar_es_Salaam")
    minutes = models.IntegerField(default=0)
    capacity = models.JSONField(default=dict)
    asset_id = models.UUIDField(null=True, blank=True)
    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)
    public = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "schedules_timetable"
        indexes = [models.Index(fields=["container_id", "service"], name="schedules_timetable_place")]


class Departure(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    service = models.CharField(max_length=80)
    origin = models.JSONField(default=dict)
    destination = models.JSONField(default=dict)
    departs_at = models.DateTimeField()
    arrives_at = models.DateTimeField()
    capacity = models.JSONField(default=dict)
    held = models.JSONField(default=dict)
    timetable = models.ForeignKey(Timetable, null=True, blank=True, on_delete=models.SET_NULL)
    asset_id = models.UUIDField(null=True, blank=True)
    public = models.BooleanField(default=False)
    status = models.CharField(max_length=12, default="scheduled")
    note = models.CharField(max_length=300, blank=True)
    time_zone = models.CharField(max_length=60, default="Africa/Dar_es_Salaam")

    class Meta:
        db_table = "schedules_departure"
        constraints = [models.UniqueConstraint(fields=["timetable", "departs_at"], name="schedules_run_once")]
        indexes = [models.Index(fields=["departs_at", "service"], name="schedules_departure_when"),
                   models.Index(fields=["container_id", "departs_at"], name="schedules_departure_place")]


class Hold(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    departure = models.ForeignKey(Departure, on_delete=models.CASCADE, related_name="holds")
    amounts = models.JSONField(default=dict)
    holder_type = models.CharField(max_length=80)
    holder_id = models.CharField(max_length=80)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "schedules_hold"
