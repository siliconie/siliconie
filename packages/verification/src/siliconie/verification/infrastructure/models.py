from django.db import models

from siliconie.kernel import new_id


class Claim(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    own = models.BooleanField(default=False)
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    kind = models.CharField(max_length=30)
    title = models.CharField(max_length=200)
    details = models.JSONField(default=dict)
    status = models.CharField(max_length=15, db_index=True)
    submitted_by = models.UUIDField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewer_id = models.UUIDField(null=True, blank=True)
    review_started_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    note = models.TextField(blank=True, default="")
    checks = models.JSONField(default=list)
    method = models.CharField(max_length=20, blank=True, default="")
    valid_until = models.DateTimeField(null=True, blank=True)
    revoked_reason = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "verification_claim"
        indexes = [models.Index(fields=["container_id", "own", "kind", "status"], name="verification_claim_open")]


class Evidence(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    claim_id = models.UUIDField(db_index=True)
    file_id = models.UUIDField(unique=True)
    label = models.CharField(max_length=120, blank=True, default="")
    added_by = models.UUIDField(null=True, blank=True)
    added_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "verification_evidence"
