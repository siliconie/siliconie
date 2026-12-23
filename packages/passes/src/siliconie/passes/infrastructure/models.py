from django.db import models

from siliconie.kernel import new_id


class Pass(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    code = models.CharField(max_length=20, unique=True)
    subject_kind = models.CharField(max_length=60, blank=True, default="")
    subject_id = models.UUIDField(null=True, blank=True)
    label = models.CharField(max_length=200, blank=True, default="")
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    holder_name = models.CharField(max_length=200, blank=True, default="")
    gates = models.JSONField(null=True, blank=True)
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateTimeField(null=True, blank=True)
    uses_allowed = models.PositiveIntegerField(default=1)
    uses = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10)
    reason = models.CharField(max_length=500, blank=True, default="")
    issued_by = models.UUIDField(null=True, blank=True)
    issued_at = models.DateTimeField(null=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "passes_pass"
        indexes = [models.Index(fields=["subject_kind", "subject_id"], name="passes_subject")]


class Scan(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    pass_id = models.UUIDField(null=True, blank=True, db_index=True)
    at = models.DateTimeField()
    by = models.UUIDField(null=True, blank=True)
    gate = models.CharField(max_length=60, blank=True, default="")
    outcome = models.CharField(max_length=15)
    undone = models.BooleanField(default=False)

    class Meta:
        db_table = "passes_scan"
