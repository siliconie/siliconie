from django.db import models

from siliconie.kernel import new_id


class Trade(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    reference = models.CharField(max_length=20)
    person_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=160)
    quantity = models.DecimalField(max_digits=18, decimal_places=4)
    unit = models.CharField(max_length=20, default="kg")
    unit_price = models.DecimalField(max_digits=16, decimal_places=2)
    currency = models.CharField(max_length=3, default="USD")
    total = models.DecimalField(max_digits=18, decimal_places=2)
    lot_id = models.UUIDField(null=True, blank=True)
    quote_id = models.UUIDField(null=True, blank=True, unique=True)
    deposit_percent = models.PositiveSmallIntegerField(default=0)
    deposit = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    incoterm = models.CharField(max_length=3, default="EXW")
    delivery_place = models.CharField(max_length=200, blank=True, default="")
    delivery_by = models.DateField(null=True, blank=True)
    terms = models.TextField(blank=True, default="")
    stage = models.CharField(max_length=12, default="agreed")
    po_number = models.CharField(max_length=60, blank=True, default="")
    inspection = models.JSONField(default=dict, blank=True)
    shipment = models.JSONField(default=dict, blank=True)
    received = models.JSONField(default=dict, blank=True)
    timeline = models.JSONField(default=list, blank=True)
    disputed = models.BooleanField(default=False)
    dispute_note = models.CharField(max_length=1000, blank=True, default="")
    deposit_invoice = models.UUIDField(null=True, blank=True)
    deposit_token = models.CharField(max_length=80, blank=True, default="")
    balance_invoice = models.UUIDField(null=True, blank=True)
    balance_token = models.CharField(max_length=80, blank=True, default="")
    made_by = models.UUIDField(null=True, blank=True)
    note = models.CharField(max_length=400, blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "trades_trade"
        constraints = [models.UniqueConstraint(fields=["container_id", "reference"], name="trades_reference_once")]
