from django.db import models

from siliconie.kernel.ids import new_id


class File(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    name = models.CharField(max_length=200)
    content_type = models.CharField(max_length=200)
    size = models.BigIntegerField()
    provider = models.CharField(max_length=60)
    key = models.CharField(max_length=500)
    status = models.CharField(max_length=10)
    purpose = models.CharField(max_length=100, blank=True, default="")
    sha256 = models.CharField(max_length=64, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    stored_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "storage_file"
        indexes = [
            models.Index(fields=["container_id", "status", "-id"], name="storage_file_place"),
            models.Index(fields=["created_by"], name="storage_file_person"),
        ]
