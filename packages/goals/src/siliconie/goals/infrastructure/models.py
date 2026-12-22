from django.db import models

from siliconie.kernel import new_id


class Goal(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=200)
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    parent_id = models.UUIDField(null=True, blank=True, db_index=True)
    description = models.TextField(blank=True, default="")
    start_on = models.DateField(null=True, blank=True)
    due_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10)
    visibility = models.CharField(max_length=10)
    weight = models.DecimalField(max_digits=6, decimal_places=2, default=1)
    progress = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    manual = models.BooleanField(default=False)
    confidence = models.CharField(max_length=10, blank=True, default="")
    agreed_by = models.UUIDField(null=True, blank=True)
    agreed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "goals_goal"


class Measure(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    goal = models.ForeignKey(Goal, on_delete=models.CASCADE, related_name="+")
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=10)
    start = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    target = models.DecimalField(max_digits=14, decimal_places=2, default=1)
    current = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    unit = models.CharField(max_length=20, blank=True, default="")
    weight = models.DecimalField(max_digits=6, decimal_places=2, default=1)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "goals_measure"


class Checkin(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    goal = models.ForeignKey(Goal, on_delete=models.CASCADE, related_name="+")
    by = models.UUIDField(null=True, blank=True, db_index=True)
    at = models.DateTimeField()
    progress = models.DecimalField(max_digits=4, decimal_places=1)
    confidence = models.CharField(max_length=10, blank=True, default="")
    note = models.CharField(max_length=2000, blank=True, default="")
    values = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "goals_checkin"
