"""Container-scoped models. Every record belongs to exactly one container.

    class Note(ContainerModel):
        title = models.CharField(max_length=200)

    Note.objects.all()   # only the current container's notes

There is no unscoped default manager. Reading across containers uses ``Model.across``, which only the system
actor may use.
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
