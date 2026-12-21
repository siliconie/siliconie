from django.db import models
from django.db.models import Q


class Link(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    container_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=60)
    from_type = models.CharField(max_length=100)
    from_id = models.CharField(max_length=64)
    to_type = models.CharField(max_length=100)
    to_id = models.CharField(max_length=64)
    from_within = models.CharField(max_length=64, blank=True, default="")
    to_within = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=10)
    note = models.CharField(max_length=500, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)
    decided_by = models.UUIDField(null=True, blank=True, db_index=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "links_link"
        indexes = [
            models.Index(fields=["from_type", "from_id"], name="links_from"),
            models.Index(fields=["to_type", "to_id"], name="links_to"),
            models.Index(fields=["from_type", "from_within"], name="links_from_within"),
            models.Index(fields=["to_type", "to_within"], name="links_to_within"),
        ]
        constraints = [
            # one standing or waiting link of a kind between the same two things, that way round
            models.UniqueConstraint(fields=["kind", "from_type", "from_id", "to_type", "to_id"],
                                    condition=~Q(status="rejected"), name="links_once"),
        ]
