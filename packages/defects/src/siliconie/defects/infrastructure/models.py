from django.db import models

from siliconie.kernel import new_id


class Defect(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=20)
    title = models.CharField(max_length=200)
    location = models.CharField(max_length=200, blank=True, default="")
    about = models.JSONField(default=dict)
    about_key = models.CharField(max_length=120, blank=True, default="", db_index=True)
    trade = models.CharField(max_length=60, blank=True, default="")
    priority = models.CharField(max_length=8, default="medium")
    description = models.TextField(blank=True, default="")
    photos = models.JSONField(default=list)
    raised_by = models.UUIDField(null=True, blank=True, db_index=True)
    raised_at = models.DateTimeField(null=True)
    assignee_id = models.UUIDField(null=True, blank=True, db_index=True)
    due_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, default="open", db_index=True)
    in_liability = models.BooleanField(null=True, blank=True)
    disputed = models.CharField(max_length=1000, blank=True, default="")
    fixed_by = models.UUIDField(null=True, blank=True)
    fixed_at = models.DateTimeField(null=True, blank=True)
    fix_note = models.TextField(blank=True, default="")
    fix_photos = models.JSONField(default=list)
    closed_by = models.UUIDField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    history = models.JSONField(default=list)

    class Meta:
        db_table = "defects_defect"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="defects_one_number")]


class Period(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    about = models.JSONField(default=dict)
    about_key = models.CharField(max_length=120)
    name = models.CharField(max_length=120)
    handed_over_on = models.DateField()
    months = models.PositiveSmallIntegerField(default=12)
    ends_on = models.DateField()
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "defects_period"
        constraints = [models.UniqueConstraint(fields=["container_id", "about_key"], name="defects_one_period")]


class Counter(models.Model):
    container_id = models.UUIDField()
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "defects_counter"
        constraints = [models.UniqueConstraint(fields=["container_id", "year"], name="defects_one_counter")]
