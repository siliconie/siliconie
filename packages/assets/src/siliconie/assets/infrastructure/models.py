from django.db import models

from siliconie.kernel import new_id


class Asset(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=60)
    name = models.CharField(max_length=120)
    identifier = models.CharField(max_length=60, blank=True)
    mode = models.CharField(max_length=30, blank=True)
    capacity_kg = models.DecimalField(max_digits=16, decimal_places=3, null=True, blank=True)
    capacity_m3 = models.DecimalField(max_digits=16, decimal_places=3, null=True, blank=True)
    seats = models.IntegerField(null=True, blank=True)
    status = models.CharField(max_length=20, default="available")
    notes = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "assets_asset"
