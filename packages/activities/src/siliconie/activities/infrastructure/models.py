from django.db import models

from siliconie.kernel import new_id


class Activity(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    kind = models.CharField(max_length=10)
    title = models.CharField(max_length=200)
    notes = models.TextField(blank=True, default="")
    subject_type = models.CharField(max_length=100, blank=True, default="")
    subject_id = models.CharField(max_length=100, blank=True, default="")
    owner_id = models.UUIDField(null=True, blank=True)
    people = models.JSONField(default=list)
    direction = models.CharField(max_length=3, blank=True, default="")
    due_at = models.DateTimeField(null=True, blank=True)
    minutes = models.PositiveIntegerField(null=True, blank=True)
    remind_minutes = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=10)
    outcome = models.TextField(blank=True, default="")
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.UUIDField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "activities_activity"
        indexes = [models.Index(fields=["container_id", "status", "due_at"], name="activities_by_place"),
                   models.Index(fields=["subject_type", "subject_id"], name="activities_by_subject"),
                   models.Index(fields=["owner_id", "status"], name="activities_by_owner")]
