from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.db.models import Q

from siliconie.kernel import new_id


class Flow(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    subject_type = models.CharField(max_length=100)
    steps = models.JSONField(default=list)
    currency = models.CharField(max_length=3, blank=True, default="")
    fixed = models.BooleanField(default=False)
    updated_by = models.UUIDField(null=True, blank=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "approvals_flow"
        constraints = [models.UniqueConstraint(fields=["container_id", "subject_type"], name="approvals_flow_one")]


class Request(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    subject_type = models.CharField(max_length=100)
    subject_id = models.CharField(max_length=100)
    title = models.CharField(max_length=300)
    fingerprint = models.CharField(max_length=200)
    steps = models.JSONField(default=list)
    amount = models.DecimalField(max_digits=30, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True, default="")
    status = models.CharField(max_length=10)
    current = models.PositiveSmallIntegerField(default=0)
    # The step it waits at, kept beside for finding what waits for a person; empty once finished.
    step_roles = models.JSONField(default=list)
    step_people = models.JSONField(default=list)
    barred = models.JSONField(default=list)
    asked_by = models.UUIDField(null=True, blank=True, db_index=True)
    note = models.CharField(max_length=2000, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    step_since = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "approvals_request"
        indexes = [models.Index(fields=["container_id", "status", "id"], name="approvals_request_status"),
                   models.Index(fields=["container_id", "subject_type", "subject_id"],
                                name="approvals_request_subject"),
                   GinIndex(fields=["step_roles"], name="approvals_request_roles"),
                   GinIndex(fields=["step_people"], name="approvals_request_people")]
        constraints = [models.UniqueConstraint(fields=["container_id", "subject_type", "subject_id"],
                                               condition=Q(status="waiting"), name="approvals_request_waiting")]


class Decision(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    request = models.ForeignKey(Request, on_delete=models.CASCADE, related_name="+")
    container_id = models.UUIDField()
    person_id = models.UUIDField(db_index=True)
    step = models.PositiveSmallIntegerField()
    answer = models.CharField(max_length=10)
    note = models.CharField(max_length=2000, blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "approvals_decision"
        constraints = [models.UniqueConstraint(fields=["request", "person_id"], name="approvals_decision_once")]
