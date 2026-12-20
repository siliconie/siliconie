from django.db import models

from siliconie.kernel import new_id


class Picked(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    repository_id = models.UUIDField(db_index=True)
    revision_id = models.UUIDField()
    source_id = models.UUIDField()
    items = models.JSONField(default=list)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "merging_picked"
