from django.db import models

from siliconie.kernel import new_id


class Rate(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(null=True, blank=True)
    base = models.CharField(max_length=3)
    quote = models.CharField(max_length=3)
    rate = models.DecimalField(max_digits=26, decimal_places=12)
    effective_at = models.DateTimeField()
    source = models.CharField(max_length=40, default="manual")
    note = models.TextField(blank=True, default="")
    recorded_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "fx_rate"
        indexes = [models.Index(fields=["container_id", "base", "quote", "-effective_at"], name="fx_rate_in_force")]
