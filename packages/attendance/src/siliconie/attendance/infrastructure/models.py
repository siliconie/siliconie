from django.db import models

from siliconie.kernel import new_id


class Day(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    day = models.DateField()
    check_in_at = models.DateTimeField(null=True, blank=True)
    check_out_at = models.DateTimeField(null=True, blank=True)
    break_minutes = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=10)
    late_minutes = models.PositiveIntegerField(default=0)
    source = models.CharField(max_length=10)
    where_in = models.CharField(max_length=200, blank=True, default="")
    where_out = models.CharField(max_length=200, blank=True, default="")
    note = models.CharField(max_length=500, blank=True, default="")
    sheet_id = models.UUIDField(null=True, blank=True, db_index=True)
    changed_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "attendance_day"
        constraints = [models.UniqueConstraint(fields=["container_id", "person_id", "day"], name="attendance_day_once")]
        indexes = [models.Index(fields=["container_id", "day"], name="attendance_day_by_day")]


class Overtime(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    day = models.DateField()
    minutes = models.PositiveIntegerField()
    reason = models.CharField(max_length=1000, blank=True, default="")
    status = models.CharField(max_length=10)
    approver_id = models.UUIDField(null=True, blank=True, db_index=True)
    decided_by = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=1000, blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "attendance_overtime"


class Sheet(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    start_on = models.DateField()
    end_on = models.DateField()
    status = models.CharField(max_length=10)
    minutes = models.PositiveIntegerField(default=0)
    overtime_minutes = models.PositiveIntegerField(default=0)
    days_worked = models.PositiveSmallIntegerField(default=0)
    days_late = models.PositiveSmallIntegerField(default=0)
    days_absent = models.PositiveSmallIntegerField(default=0)
    days_off = models.PositiveSmallIntegerField(default=0)
    approver_id = models.UUIDField(null=True, blank=True, db_index=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=1000, blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "attendance_sheet"
