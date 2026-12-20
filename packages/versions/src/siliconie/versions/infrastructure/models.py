from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.db.models.functions import Lower

from siliconie.kernel import new_id


class Repository(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=100)
    title = models.CharField(max_length=300)
    description = models.TextField(blank=True, default="")
    status = models.CharField(max_length=10)
    subject_type = models.CharField(max_length=100, blank=True, default="")
    subject_id = models.CharField(max_length=100, blank=True, default="")
    main_id = models.UUIDField()
    revisions = models.PositiveIntegerField(default=0)
    created_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "versions_repository"
        indexes = [models.Index(fields=["container_id", "subject_type", "subject_id"], name="versions_repo_subject")]


class Branch(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    repository_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=80)
    head_id = models.UUIDField(null=True, blank=True)
    base_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=10)
    protected = models.BooleanField(default=False)
    created_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "versions_branch"
        constraints = [models.UniqueConstraint("repository_id", Lower("name"), condition=models.Q(status="open"),
                                               name="versions_branch_name")]


class Item(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    repository_id = models.UUIDField(db_index=True)
    type = models.CharField(max_length=60)

    class Meta:
        db_table = "versions_item"


class Content(models.Model):
    """What an item said. Never changed, only erased."""

    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    repository_id = models.UUIDField(db_index=True)
    item_id = models.UUIDField()
    title = models.CharField(max_length=300, blank=True)
    body = models.TextField(blank=True, default="")
    fields = models.JSONField(default=dict)
    files = models.JSONField(default=list)
    hash = models.CharField(max_length=64, blank=True)
    erased_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "versions_content"
        constraints = [models.UniqueConstraint(fields=["item_id", "hash"], condition=~models.Q(hash=""),
                                               name="versions_content_once")]
        indexes = [GinIndex(fields=["files"], name="versions_content_files", opclasses=["jsonb_path_ops"])]


class Revision(models.Model):
    """``entries`` is the whole tree in a snapshot (``snapshot_id`` empty), else what differs from its snapshot: item
    id -> [content, parent, rank], or null for one that is gone."""

    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    repository_id = models.UUIDField()
    branch_id = models.UUIDField()
    number = models.PositiveIntegerField()
    how = models.CharField(max_length=10)
    parent_id = models.UUIDField(null=True, blank=True)
    merged_id = models.UUIDField(null=True, blank=True)
    message = models.TextField(blank=True, default="")
    hash = models.CharField(max_length=64)
    items = models.PositiveIntegerField()
    changed = models.JSONField(default=dict)
    snapshot_id = models.UUIDField(null=True, blank=True)
    entries = models.JSONField(default=dict)
    created_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "versions_revision"
        constraints = [models.UniqueConstraint(fields=["repository_id", "number"], name="versions_revision_number")]
        indexes = [models.Index(fields=["branch_id", "number"], name="versions_revision_branch")]


class Edition(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    repository_id = models.UUIDField()
    revision_id = models.UUIDField()
    name = models.CharField(max_length=80)
    note = models.TextField(blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "versions_edition"
        constraints = [models.UniqueConstraint("repository_id", Lower("name"), name="versions_edition_name")]
