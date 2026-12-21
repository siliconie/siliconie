from django.db import models


class Share(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    container_id = models.UUIDField()
    subject_type = models.CharField(max_length=100)
    subject_id = models.CharField(max_length=64)
    within = models.CharField(max_length=64, blank=True, default="")
    options = models.JSONField(default=dict, blank=True)
    token_hash = models.CharField(max_length=64, unique=True)
    note = models.CharField(max_length=200, blank=True, default="")
    sign_in = models.BooleanField(default=False)
    ends_at = models.DateTimeField()
    created_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)
    revoked_by = models.UUIDField(null=True, blank=True, db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    opens = models.PositiveIntegerField(default=0)
    opened_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "sharing_share"
        indexes = [
            models.Index(fields=["subject_type", "subject_id"], name="sharing_subject"),
            models.Index(fields=["subject_type", "within"], name="sharing_within"),
            models.Index(fields=["container_id", "id"], name="sharing_place"),
        ]
