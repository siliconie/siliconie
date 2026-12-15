from django.db import models

from siliconie.kernel import new_id

MONEY = {"max_digits": 16, "decimal_places": 2}
SIZE = {"max_digits": 16, "decimal_places": 3}


class Booking(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    shipper_id = models.UUIDField()
    departure_id = models.UUIDField()
    mode = models.CharField(max_length=8)
    reference = models.CharField(max_length=60, blank=True)
    description = models.CharField(max_length=500)
    kg = models.DecimalField(**SIZE, default=0)
    m3 = models.DecimalField(**SIZE, default=0)
    pieces = models.IntegerField(default=0)
    dangerous = models.BooleanField(default=False)
    value = models.DecimalField(**MONEY, default=0)
    currency = models.CharField(max_length=3, default="TZS")
    consignee_name = models.CharField(max_length=120, blank=True)
    consignee_phone = models.CharField(max_length=30, blank=True)
    origin = models.JSONField(default=dict)
    destination = models.JSONField(default=dict)
    departs_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=12, default="requested")
    bill_number = models.CharField(max_length=20, blank=True)
    charge = models.DecimalField(**MONEY, default=0)
    hold_id = models.UUIDField(null=True, blank=True)
    steps = models.JSONField(default=list)
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "freight_booking"
        constraints = [models.UniqueConstraint(fields=["bill_number"], condition=~models.Q(bill_number=""),
                                               name="freight_bill_once")]
        indexes = [models.Index(fields=["shipper_id", "id"], name="freight_booking_shipper"),
                   models.Index(fields=["container_id", "id"], name="freight_booking_carrier")]
