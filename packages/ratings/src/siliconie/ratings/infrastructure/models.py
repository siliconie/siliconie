from django.db import models

from siliconie.kernel import new_id


class Rating(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    type = models.CharField(max_length=80)
    subject_id = models.CharField(max_length=80)
    person_id = models.UUIDField(db_index=True)
    score = models.SmallIntegerField()
    criteria = models.JSONField(default=dict)
    text = models.TextField(blank=True, default="")
    reply = models.TextField(blank=True, default="")
    replied_by = models.UUIDField(null=True, blank=True)
    replied_at = models.DateTimeField(null=True, blank=True)
    hidden = models.BooleanField(default=False)
    hidden_reason = models.CharField(max_length=300, blank=True, default="")
    hidden_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "ratings_rating"
        indexes = [models.Index(fields=["type", "subject_id"], name="ratings_subject")]
        constraints = [models.UniqueConstraint(fields=["type", "subject_id", "person_id"], name="ratings_once")]
