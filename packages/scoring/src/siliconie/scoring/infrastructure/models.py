from django.db import models

from siliconie.kernel import new_id


class Sheet(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    title = models.CharField(max_length=200)
    criteria = models.JSONField(default=list)
    needed = models.PositiveSmallIntegerField(default=1)
    pass_mark = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    tie_break = models.CharField(max_length=40, blank=True, default="")
    subject_type = models.CharField(max_length=100, blank=True, default="")
    subject_id = models.CharField(max_length=100, blank=True, default="")
    status = models.CharField(max_length=10)
    results = models.JSONField(default=list)
    reason = models.CharField(max_length=1000, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    opened_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "scoring_sheet"
        indexes = [models.Index(fields=["container_id", "status", "id"], name="scoring_sheet_status"),
                   models.Index(fields=["container_id", "subject_type", "subject_id"], name="scoring_sheet_subject")]


class Entry(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    sheet = models.ForeignKey(Sheet, on_delete=models.CASCADE, related_name="+")
    label = models.CharField(max_length=200)
    subject_id = models.CharField(max_length=100, blank=True, default="")
    values = models.JSONField(default=dict)
    position = models.PositiveIntegerField(default=0)
    excluded = models.CharField(max_length=1000, blank=True, default="")

    class Meta:
        db_table = "scoring_entry"


class Scorer(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    sheet = models.ForeignKey(Sheet, on_delete=models.CASCADE, related_name="scorers")
    container_id = models.UUIDField()
    person_id = models.UUIDField(db_index=True)
    status = models.CharField(max_length=15)
    marks = models.JSONField(default=dict)
    reason = models.CharField(max_length=1000, blank=True, default="")
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "scoring_scorer"
        constraints = [models.UniqueConstraint(fields=["sheet", "person_id"], name="scoring_scorer_once")]
