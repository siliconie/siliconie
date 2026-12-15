from django.db import models

from siliconie.kernel import new_id

SIZE = {"max_digits": 18, "decimal_places": 3}
MONEY = {"max_digits": 16, "decimal_places": 2}


class Location(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    code = models.CharField(max_length=30)
    kind = models.CharField(max_length=10, default="rack")
    note = models.CharField(max_length=200, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "warehouse_location"
        constraints = [models.UniqueConstraint(fields=["container_id", "code"], name="warehouse_location_once")]


class Lot(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    client_id = models.UUIDField()
    sku = models.CharField(max_length=30)
    description = models.CharField(max_length=300)
    location = models.ForeignKey(Location, on_delete=models.PROTECT)
    unit = models.CharField(max_length=20, blank=True)
    quantity = models.DecimalField(**SIZE, default=0)
    reserved = models.DecimalField(**SIZE, default=0)
    reference = models.CharField(max_length=60, blank=True)
    declaration_id = models.UUIDField(null=True, blank=True)
    held = models.BooleanField(default=False)
    received_at = models.DateTimeField()

    class Meta:
        db_table = "warehouse_lot"
        indexes = [models.Index(fields=["container_id", "client_id"], name="warehouse_lot_client"),
                   models.Index(fields=["declaration_id"], name="warehouse_lot_declaration")]


class Movement(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    client_id = models.UUIDField()
    lot = models.ForeignKey(Lot, on_delete=models.CASCADE)
    kind = models.CharField(max_length=10)
    quantity = models.DecimalField(**SIZE, default=0)
    from_location = models.UUIDField(null=True, blank=True)
    to_location = models.UUIDField(null=True, blank=True)
    reference = models.CharField(max_length=60, blank=True)
    note = models.CharField(max_length=300, blank=True)
    at = models.DateTimeField()

    class Meta:
        db_table = "warehouse_movement"


class Release(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    client_id = models.UUIDField()
    lines = models.JSONField(default=list)
    deliver_to = models.JSONField(default=dict)
    reference = models.CharField(max_length=60, blank=True)
    note = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=12, default="requested")
    charge = models.DecimalField(**MONEY, default=0)
    created_at = models.DateTimeField()
    dispatched_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "warehouse_release"
        indexes = [models.Index(fields=["container_id", "id"], name="warehouse_release_place"),
                   models.Index(fields=["client_id", "id"], name="warehouse_release_client")]
