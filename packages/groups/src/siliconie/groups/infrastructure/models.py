from django.db import models

from siliconie.kernel import new_id


class Group(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=40, blank=True, default="")
    parent_id = models.UUIDField(null=True, blank=True)
    description = models.TextField(blank=True, default="")
    meets = models.CharField(max_length=120, blank=True, default="")
    location = models.CharField(max_length=200, blank=True, default="")
    joining = models.CharField(max_length=10, default="request")
    capacity = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=10, default="active")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "groups_group"


class Member(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    group_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    role = models.CharField(max_length=10, default="member")
    status = models.CharField(max_length=10, default="active")
    joined_on = models.DateField(null=True, blank=True)
    left_on = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        db_table = "groups_member"
        constraints = [models.UniqueConstraint(fields=["group_id", "person_id"], name="groups_member_once")]


class Meeting(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    group_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField(db_index=True)
    held_on = models.DateField()
    title = models.CharField(max_length=120, blank=True, default="")
    location = models.CharField(max_length=200, blank=True, default="")
    adults = models.PositiveIntegerField(null=True, blank=True)
    children = models.PositiveIntegerField(null=True, blank=True)
    visitors = models.PositiveIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    recorded_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "groups_meeting"


class Attendance(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    meeting_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField()
    status = models.CharField(max_length=10, default="present")

    class Meta:
        db_table = "groups_attendance"
        constraints = [models.UniqueConstraint(fields=["meeting_id", "person_id"], name="groups_marked_once")]
