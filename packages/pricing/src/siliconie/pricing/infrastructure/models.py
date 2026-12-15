from django.db import models

from siliconie.kernel import new_id


class Rate(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    service = models.CharField(max_length=80)
    name = models.CharField(max_length=120)
    area = models.JSONField(default=dict)
    currency = models.CharField(max_length=3, default="TZS")
    base = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    per_kg = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    per_km = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    minimum = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    free_over = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    surcharges = models.JSONField(default=list)
    eta_days = models.IntegerField(null=True, blank=True)
    active = models.BooleanField(default=True)
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "pricing_rate"
        indexes = [models.Index(fields=["container_id", "service"], name="pricing_rate_place")]
