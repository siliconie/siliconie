"""Authority's tables. Platform tables, not row-isolated: a decision reads assignments along a container's whole
path, across boundaries. The store always filters by container itself."""
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q

from siliconie.kernel import new_id


class Role(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    code = models.CharField(max_length=63)
    label = models.CharField(max_length=120)
    audience = models.CharField(max_length=63)
    container_id = models.UUIDField(null=True, blank=True, db_index=True)
    permissions = ArrayField(models.CharField(max_length=200), default=list, blank=True)
    added_permissions = ArrayField(models.CharField(max_length=200), default=list, blank=True)
    wildcard = models.CharField(max_length=2, blank=True, default="")
    crosses_boundaries = models.BooleanField(default=False)
    suggested = models.BooleanField(default=False)
    retired = models.BooleanField(default=False)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "authority_role"
        constraints = [
            models.UniqueConstraint(fields=["code"], condition=Q(container_id__isnull=True),
                                    name="authority_platform_role_code"),
            models.UniqueConstraint(fields=["container_id", "code"], condition=Q(container_id__isnull=False),
                                    name="authority_custom_role_code"),
        ]


class Assignment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    person_id = models.UUIDField()
    container_id = models.UUIDField(db_index=True)
    role_id = models.UUIDField(db_index=True)
    status = models.CharField(max_length=20, default="active")
    effective_from = models.DateTimeField(null=True, blank=True)
    effective_until = models.DateTimeField(null=True, blank=True)
    origin = models.CharField(max_length=30, default="grant")
    assigned_by = models.UUIDField(null=True, blank=True)
    revoked_by = models.UUIDField(null=True, blank=True)
    reason = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    changed_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "authority_assignment"
        indexes = [models.Index(fields=["person_id", "container_id"], name="authority_assignment_holder"),
                   models.Index(fields=["status", "effective_until"], name="authority_assignment_due")]
        constraints = [models.UniqueConstraint(fields=["person_id", "container_id", "role_id"],
                                               condition=Q(status__in=["active", "suspended"]),
                                               name="authority_one_live_assignment")]


class Relationship(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    resource = models.CharField(max_length=200)
    resource_id = models.CharField(max_length=100)
    container_id = models.UUIDField(db_index=True)
    owner_id = models.UUIDField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=20, default="owned")
    previous_owner_id = models.UUIDField(null=True, blank=True)
    orphaned_at = models.DateTimeField(null=True, blank=True)
    parent_resource = models.CharField(max_length=200, blank=True, default="")
    parent_id = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    changed_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "authority_relationship"
        constraints = [models.UniqueConstraint(fields=["resource", "resource_id"], name="authority_one_relationship")]
        indexes = [models.Index(fields=["parent_resource", "parent_id"], name="authority_rel_parent")]


class Link(models.Model):
    """A relation to a record held by a person, by the holders of a role, or by the members of a place."""

    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    record = models.ForeignKey(Relationship, on_delete=models.CASCADE, related_name="links")
    container_id = models.UUIDField(db_index=True)
    relation = models.CharField(max_length=60)
    subject_kind = models.CharField(max_length=10)
    subject_id = models.CharField(max_length=100)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "authority_link"
        constraints = [models.UniqueConstraint(fields=["record", "relation", "subject_kind", "subject_id"],
                                               name="authority_one_link")]
        indexes = [models.Index(fields=["subject_kind", "subject_id"], name="authority_link_subject")]


class Entitlements(models.Model):
    container_id = models.UUIDField(primary_key=True)
    keys = ArrayField(models.CharField(max_length=200), default=list, blank=True)
    changed_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "authority_entitlements"


class Crossing(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    person_id = models.UUIDField()
    container_id = models.UUIDField(db_index=True)
    reason = models.CharField(max_length=500)
    opened_at = models.DateTimeField()
    until = models.DateTimeField()
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "authority_crossing"
        indexes = [models.Index(fields=["person_id", "container_id"], name="authority_crossing_holder")]
