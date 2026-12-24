from django.db import models

from siliconie.kernel import new_id


class Folder(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=100)
    parent_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "media_folder"


class Asset(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    file_id = models.UUIDField()
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=10, db_index=True)
    content_type = models.CharField(max_length=200, blank=True, default="")
    size = models.BigIntegerField(default=0)
    alt = models.CharField(max_length=500, blank=True, default="")
    caption = models.CharField(max_length=1000, blank=True, default="")
    credit = models.CharField(max_length=200, blank=True, default="")
    folder_id = models.UUIDField(null=True, blank=True, db_index=True)
    tags = models.JSONField(default=list, blank=True)
    uploaded_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "media_asset"
        constraints = [models.UniqueConstraint(fields=["container_id", "file_id"], name="media_one_asset_per_file")]


class Use(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=60)
    thing = models.UUIDField()
    label = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "media_use"
        indexes = [models.Index(fields=["kind", "thing"], name="media_use_thing")]
        constraints = [models.UniqueConstraint(fields=["asset", "kind", "thing"], name="media_one_use")]
