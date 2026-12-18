"""Logistics' tables."""
from __future__ import annotations

from django.db import models

MONEY = {"max_digits": 16, "decimal_places": 2}
LABEL = "siliconie_logistics"


class Carrier(models.Model):
    container_id = models.UUIDField(primary_key=True)
    name = models.CharField(max_length=120)
    modes = models.JSONField(default=list, blank=True)
    description = models.TextField(blank=True, default="")
    phone = models.CharField(max_length=30, blank=True, default="")
    public = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        app_label = LABEL
        db_table = "logistics_carrier"


class Shipment(models.Model):
    id = models.UUIDField(primary_key=True)
    tracking_code = models.CharField(max_length=12, unique=True)
    shipper_id = models.UUIDField(db_index=True)
    status = models.CharField(max_length=12, default="unassigned")
    carrier_id = models.UUIDField(null=True, blank=True, db_index=True)
    offered_to = models.UUIDField(null=True, blank=True, db_index=True)
    driver_id = models.UUIDField(null=True, blank=True, db_index=True)
    vehicle_id = models.UUIDField(null=True, blank=True)
    source_type = models.CharField(max_length=60, blank=True, default="")
    source_id = models.CharField(max_length=64, blank=True, default="")
    reference = models.CharField(max_length=60, blank=True, default="")
    origin = models.JSONField(default=dict, blank=True)
    destination = models.JSONField(default=dict, blank=True)
    recipient = models.UUIDField(null=True, blank=True, db_index=True)
    recipient_name = models.CharField(max_length=120, blank=True, default="")
    recipient_phone = models.CharField(max_length=30, blank=True, default="")
    items = models.JSONField(default=list, blank=True)
    weight_grams = models.IntegerField(default=0)
    value = models.DecimalField(**MONEY, default=0)
    currency = models.CharField(max_length=3, blank=True, default="")
    fee = models.DecimalField(**MONEY, default=0)
    collect = models.DecimalField(**MONEY, default=0)
    delivery_code = models.CharField(max_length=10, blank=True, default="")
    code_required = models.BooleanField(default=True)
    proof = models.JSONField(default=dict, blank=True)
    note = models.CharField(max_length=500, blank=True, default="")
    extras = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)
    delivered_at = models.DateTimeField(null=True)

    class Meta:
        app_label = LABEL
        db_table = "logistics_shipment"
