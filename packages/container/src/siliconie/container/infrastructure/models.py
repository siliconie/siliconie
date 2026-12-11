"""Container's tables. They are platform tables, not row-isolated: they define the boundaries the kernel isolates
by, and a person's own containers are read across many of them. The store always filters by container itself."""
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.db.models import Q

from siliconie.kernel import new_id


class Kind(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=200)
    parent = models.CharField(max_length=64, null=True, blank=True)
    abstract = models.BooleanField(default=False)
    can_be_root = models.BooleanField(default=False)
    parents = ArrayField(models.CharField(max_length=64), default=list, blank=True)
    isolates = models.BooleanField(default=False)
    defaults = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, default="active")
    package = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "container_kind"


class Container(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    kind = models.CharField(max_length=64, db_index=True)
    path = ArrayField(models.UUIDField())
    parent_id = models.UUIDField(null=True, blank=True, db_index=True)
    slug = models.CharField(max_length=63)
    name = models.CharField(max_length=200)
    display_name = models.CharField(max_length=200, blank=True, default="")
    description = models.TextField(blank=True, default="")
    visibility = models.CharField(max_length=20, default="protected")
    status = models.CharField(max_length=20, default="active", db_index=True)
    avatar_file_id = models.UUIDField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    origin_type = models.CharField(max_length=50, blank=True, default="")
    origin_id = models.CharField(max_length=100, blank=True, default="")
    origin_version = models.IntegerField(null=True, blank=True)
    actor_id = models.UUIDField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)
    version = models.IntegerField(default=1)

    class Meta:
        db_table = "container_container"
        indexes = [GinIndex(fields=["path"], name="container_path_gin")]
        constraints = [
            models.UniqueConstraint(fields=["parent_id", "slug"], condition=Q(parent_id__isnull=False),
                                    name="container_slug_among_siblings"),
            models.UniqueConstraint(fields=["slug"], condition=Q(parent_id__isnull=True),
                                    name="container_slug_among_roots"),
        ]


class Membership(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    member_id = models.UUIDField(db_index=True)
    member_kind = models.CharField(max_length=20, default="person")
    status = models.CharField(max_length=20, default="active")
    origin = models.CharField(max_length=20, default="joined")
    origin_id = models.CharField(max_length=100, blank=True, default="")
    joined_at = models.DateTimeField(null=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    changed_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "container_membership"
        constraints = [models.UniqueConstraint(fields=["container_id", "member_id"], name="container_one_membership")]


class Invitation(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    type = models.CharField(max_length=10)
    code_digest = models.CharField(max_length=128, unique=True)
    roles = ArrayField(models.CharField(max_length=64), default=list, blank=True)
    email = models.CharField(max_length=254, blank=True, default="")
    invitee_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=20, default="pending")
    uses = models.IntegerField(default=0)
    max_uses = models.IntegerField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "container_invitation"


class JoinRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    status = models.CharField(max_length=20, default="pending")
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(null=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "container_join_request"


class Template(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=64)
    description = models.TextField(blank=True, default="")
    visibility = models.CharField(max_length=20, default="protected")
    settings = models.JSONField(default=dict, blank=True)
    entitlements = ArrayField(models.CharField(max_length=100), default=list, blank=True)
    needs_approval = models.BooleanField(default=False)
    requirements = models.JSONField(default=dict, blank=True)
    standalone = models.BooleanField(default=False)
    inside = models.CharField(max_length=10, default="anywhere")
    parents = ArrayField(models.CharField(max_length=64), default=list, blank=True)
    status = models.CharField(max_length=20, default="active")
    version = models.IntegerField(default=1)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "container_template"


class TemplateChild(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    template = models.ForeignKey(Template, on_delete=models.CASCADE, related_name="children")
    child = models.ForeignKey(Template, on_delete=models.PROTECT, related_name="used_in")
    order = models.IntegerField(default=0)
    name = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "container_template_child"


class Build(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    template = models.ForeignKey(Template, on_delete=models.PROTECT, related_name="builds")
    person_id = models.UUIDField()
    name = models.CharField(max_length=200, blank=True, default="")
    slug = models.CharField(max_length=63, blank=True, default="")
    parent_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=20, default="pending")
    container_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.UUIDField(null=True, blank=True)
    evidence = models.JSONField(default=dict, blank=True)
    note = models.TextField(blank=True, default="")

    class Meta:
        db_table = "container_template_build"


class BuildNote(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    build = models.ForeignKey(Build, on_delete=models.CASCADE, related_name="notes")
    action = models.CharField(max_length=20)
    person_id = models.UUIDField(null=True, blank=True)
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "container_template_build_note"
        indexes = [models.Index(fields=["build", "created_at"])]
