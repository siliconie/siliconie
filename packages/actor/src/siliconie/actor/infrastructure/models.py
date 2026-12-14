"""Actor's tables, in Django. The application never sees them: ``store.py`` maps them to the domain's records.

Actors are platform-wide: one person or organisation spans many containers, and is known before any container
is. The base table holds what every kind shares; a kind with data of its own keeps a table whose primary key is
the base row's id (class-table inheritance). Other packages point only at the base id, never at a kind's table.
"""
from django.db import models

from siliconie.kernel.ids import new_id

from ..domain.entities import ACTIVE


class Actor(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    kind = models.CharField(max_length=60, db_index=True)
    display_name = models.CharField(max_length=200, blank=True)
    avatar_file_id = models.UUIDField(null=True)
    status = models.CharField(max_length=10, default=ACTIVE)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "actor_actor"


class Handle(models.Model):
    """One handle namespace across every kind of actor: ``@name`` always means one actor."""

    value = models.CharField(max_length=30, primary_key=True)
    actor = models.OneToOneField(Actor, on_delete=models.CASCADE, related_name="handle")
    created_at = models.DateTimeField()

    class Meta:
        db_table = "actor_handle"


class Organisation(models.Model):
    """An organisation's own part, keyed by its actor's id."""

    actor = models.OneToOneField(Actor, on_delete=models.CASCADE, primary_key=True, db_column="id",
                                 related_name="organisation")
    represents_kind = models.CharField(max_length=40, blank=True)
    represents = models.CharField(max_length=64, blank=True)

    class Meta:
        db_table = "actor_organisation"
        constraints = [models.UniqueConstraint(fields=["represents_kind", "represents"],
                                               condition=~models.Q(represents=""), name="actor_represented_once")]
