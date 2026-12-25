from django.db import models

from siliconie.kernel import new_id


class Lot(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    code = models.CharField(max_length=20, unique=True)
    product = models.CharField(max_length=160)
    quantity = models.DecimalField(max_digits=18, decimal_places=3)
    unit = models.CharField(max_length=20, default="kg")
    origin = models.CharField(max_length=200, blank=True, default="")
    region = models.CharField(max_length=80, blank=True, default="")
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)
    attributes = models.JSONField(default=dict, blank=True)
    public = models.BooleanField(default=False)
    status = models.CharField(max_length=10, default="active")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "lots_lot"


class LotLink(models.Model):
    parent_id = models.UUIDField(db_index=True)
    child_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=10)
    quantity = models.DecimalField(max_digits=18, decimal_places=3)

    class Meta:
        db_table = "lots_link"
        constraints = [models.UniqueConstraint(fields=["parent_id", "child_id"], name="lots_link_once")]


class LotEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    lot_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField()
    seq = models.PositiveIntegerField()
    kind = models.CharField(max_length=12)
    at = models.DateTimeField()
    by = models.UUIDField(null=True, blank=True)
    data = models.JSONField(default=dict, blank=True)
    note = models.CharField(max_length=500, blank=True, default="")
    prev = models.CharField(max_length=64, blank=True, default="")
    hash = models.CharField(max_length=64)

    class Meta:
        db_table = "lots_event"
        constraints = [models.UniqueConstraint(fields=["lot_id", "seq"], name="lots_event_seq_once")]
