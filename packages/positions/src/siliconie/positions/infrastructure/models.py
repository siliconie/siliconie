from django.db import models

from siliconie.kernel import new_id


class Job(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    responsibilities = models.TextField(blank=True, default="")
    requirements = models.TextField(blank=True, default="")
    family = models.CharField(max_length=60, blank=True, default="")
    level = models.CharField(max_length=60, blank=True, default="")
    pay_min = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    pay_max = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True, default="")
    archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "positions_job"


class Position(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    job = models.ForeignKey(Job, on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=120, blank=True, default="")
    unit_id = models.UUIDField(null=True, blank=True)
    reports_to_id = models.UUIDField(null=True, blank=True, db_index=True)
    headcount = models.PositiveIntegerField(default=1)
    roles = models.JSONField(default=list)
    cost_centre = models.CharField(max_length=40, blank=True, default="")
    status = models.CharField(max_length=10)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "positions_position"


class Path(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    from_position = models.ForeignKey(Position, on_delete=models.CASCADE, related_name="+")
    to_position = models.ForeignKey(Position, on_delete=models.CASCADE, related_name="+")
    note = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        db_table = "positions_path"
        constraints = [models.UniqueConstraint(fields=["from_position", "to_position"], name="positions_path_once")]


class Successor(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    position = models.ForeignKey(Position, on_delete=models.CASCADE, related_name="+")
    person_id = models.UUIDField(db_index=True)
    readiness = models.CharField(max_length=10)
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "positions_successor"
        constraints = [models.UniqueConstraint(fields=["position", "person_id"], name="positions_successor_once")]
