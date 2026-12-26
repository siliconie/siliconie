from django.db import models

from siliconie.kernel import new_id


class Checklist(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=20, default="safety")
    items = models.JSONField(default=list)
    pass_mark = models.PositiveSmallIntegerField(default=80)
    version = models.PositiveIntegerField(default=1)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "inspections_checklist"


class Inspection(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=20)
    checklist_id = models.UUIDField()
    checklist_name = models.CharField(max_length=120)
    version = models.PositiveIntegerField()
    kind = models.CharField(max_length=20)
    items = models.JSONField(default=list)
    pass_mark = models.PositiveSmallIntegerField()
    subject = models.CharField(max_length=200)
    about = models.JSONField(default=dict)
    about_key = models.CharField(max_length=120, blank=True, default="", db_index=True)
    inspector_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=10, default="open")
    score = models.FloatField(null=True, blank=True)
    passed = models.BooleanField(null=True, blank=True)
    critical_failed = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(null=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "inspections_inspection"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="inspections_one_number")]


class Action(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    inspection_id = models.UUIDField(db_index=True)
    item_key = models.CharField(max_length=40)
    title = models.CharField(max_length=300)
    critical = models.BooleanField(default=False)
    owner_id = models.UUIDField(null=True, blank=True, db_index=True)
    due_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, default="open", db_index=True)
    done_by = models.UUIDField(null=True, blank=True)
    done_at = models.DateTimeField(null=True, blank=True)
    done_note = models.CharField(max_length=1000, blank=True, default="")
    verified_by = models.UUIDField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "inspections_action"


class Counter(models.Model):
    container_id = models.UUIDField()
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "inspections_counter"
        constraints = [models.UniqueConstraint(fields=["container_id", "year"], name="inspections_one_counter")]
