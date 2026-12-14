from django.db import models

from siliconie.kernel import new_id


class Address(models.Model):
    """An address a person saved."""

    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    owner_id = models.UUIDField(db_index=True)
    label = models.CharField(max_length=100, blank=True)
    value = models.JSONField(default=dict)
    default = models.BooleanField(default=False)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "geo_address"
        ordering = ["-default", "label", "created_at"]
