from django.db import models

from siliconie.kernel import new_id


class Consent(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    person_id = models.UUIDField()
    container_id = models.UUIDField()
    granted_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ai_consent"
        constraints = [models.UniqueConstraint(fields=["person_id", "container_id"], name="ai_one_consent")]


class Draft(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    task = models.CharField(max_length=20)
    instruction = models.TextField(blank=True, default="")
    subject_kind = models.CharField(max_length=60, blank=True, default="")
    subject_id = models.CharField(max_length=100, blank=True, default="")
    input_chars = models.PositiveIntegerField(default=0)
    output = models.TextField(blank=True, default="")
    status = models.CharField(max_length=10)
    provider = models.CharField(max_length=60, blank=True, default="")
    model = models.CharField(max_length=100, blank=True, default="")
    tokens_in = models.PositiveIntegerField(default=0)
    tokens_out = models.PositiveIntegerField(default=0)
    error = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    applied_at = models.DateTimeField(null=True, blank=True)
    applied_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "ai_draft"
        indexes = [models.Index(fields=["container_id", "created_at"], name="ai_draft_place_at")]
