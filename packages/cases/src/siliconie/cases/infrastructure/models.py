from django.db import models

from siliconie.kernel import new_id


class Case(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    category = models.CharField(max_length=60, blank=True, default="")
    priority = models.CharField(max_length=10)
    status = models.CharField(max_length=10)
    confidential = models.BooleanField(default=False)
    subject_type = models.CharField(max_length=100, blank=True, default="")
    subject_id = models.CharField(max_length=100, blank=True, default="")
    raised_by = models.UUIDField(null=True, blank=True, db_index=True)
    assignee_id = models.UUIDField(null=True, blank=True)
    respond_by = models.DateTimeField(null=True, blank=True)
    resolve_by = models.DateTimeField(null=True, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    respond_missed_at = models.DateTimeField(null=True, blank=True)
    resolve_missed_at = models.DateTimeField(null=True, blank=True)
    level = models.PositiveIntegerField(default=0)
    resolution = models.TextField(blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)
    contact = models.JSONField(default=dict)
    channel = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        db_table = "cases_case"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="cases_number_in_place")]
        indexes = [models.Index(fields=["container_id", "status", "id"], name="cases_by_place"),
                   models.Index(fields=["assignee_id", "status"], name="cases_by_assignee"),
                   models.Index(fields=["subject_type", "subject_id"], name="cases_by_subject")]


class Note(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    case = models.ForeignKey(Case, on_delete=models.CASCADE, related_name="+")
    author_id = models.UUIDField(null=True, blank=True, db_index=True)
    text = models.TextField()
    kind = models.CharField(max_length=10, default="note")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "cases_note"


class Sequence(models.Model):
    """The last case number in a place."""

    container_id = models.UUIDField(primary_key=True)
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "cases_sequence"
