"""Container-scoped models. Every record belongs to exactly one container.

    class Note(ContainerModel):
        title = models.CharField(max_length=200)

    Note.objects.all()   # only the current container's notes

There is no unscoped default manager. Reading across containers uses ``Model.across``, which only the system
actor may use.

A model that keeps deleted records for a while inherits ``SoftDeleteModel``: ``delete()`` marks the record, the
default manager hides it, ``restore()`` brings it back, and ``purge_deleted()`` (the ``siliconie_purge``
command) removes it for good once ``kernel.deleted_retention`` has passed.
"""
from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from django.db import models

from .context import current
from .errors import Forbidden
from .ids import new_id


class ScopedManager(models.Manager):
    def get_queryset(self):
        ctx = current()  # refuses when no context is active, rather than returning every container's rows
        return super().get_queryset().filter(container_id=ctx.container.id)


class AcrossManager(models.Manager):
    def get_queryset(self):
        if not current().actor.system:
            raise Forbidden(_("Only the system actor reads across containers."), code="system_only")
        return super().get_queryset()


class ContainerModel(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True, editable=False)

    objects = ScopedManager()
    across = AcrossManager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        ctx = current()
        if self.container_id is None:
            self.container_id = ctx.container.id
        elif self.container_id != ctx.container.id and not ctx.actor.system:
            raise Forbidden(_("This record belongs to another container."), code="other_container")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        ctx = current()
        if self.container_id != ctx.container.id and not ctx.actor.system:
            raise Forbidden(_("This record belongs to another container."), code="other_container")
        return super().delete(*args, **kwargs)


class LiveManager(ScopedManager):
    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


class SoftDeleteModel(ContainerModel):
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True, editable=False)

    objects = LiveManager()
    with_deleted = ScopedManager()
    across = AcrossManager()

    class Meta:
        abstract = True

    def delete(self, *args, **kwargs):
        """Mark the record deleted. It stays restorable until it is purged."""
        ctx = current()
        if self.container_id != ctx.container.id and not ctx.actor.system:
            raise Forbidden(_("This record belongs to another container."), code="other_container")
        if self.deleted_at is None:
            self.deleted_at = ctx.now
            self.save(update_fields=["deleted_at"])
        return 1, {self._meta.label: 1}

    def restore(self) -> None:
        self.deleted_at = None
        self.save(update_fields=["deleted_at"])

    def purge(self) -> None:
        """Remove the record for good."""
        ContainerModel.delete(self)


def soft_delete_models() -> list[type[SoftDeleteModel]]:
    from django.apps import apps

    return [m for m in apps.get_models() if issubclass(m, SoftDeleteModel)]


def purge_deleted(now=None) -> int:
    """Remove, for good, records deleted longer ago than their container's ``kernel.deleted_retention``.
    Runs as the system actor."""
    from datetime import timedelta

    from django.utils import timezone

    from .contracts import registry
    from .isolation import system_context
    from .settings import resolve

    now = now or timezone.now()
    directory = registry.one("kernel.container_directory")
    removed = 0
    with system_context():
        for model in soft_delete_models():
            deleted = model.across.filter(deleted_at__isnull=False)
            for cid in deleted.values_list("container_id", flat=True).distinct():
                ref = directory.resolve(cid)
                keep = resolve("kernel.deleted_retention", ref) if ref is not None else 0
                n, _counts = deleted.filter(container_id=cid, deleted_at__lt=now - timedelta(seconds=keep)).delete()
                removed += n
    return removed
