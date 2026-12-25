from django.db import models

from siliconie.kernel import new_id


class Service(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    summary = models.TextField(blank=True, default="")
    minutes = models.PositiveIntegerField(default=60)
    buffer_minutes = models.PositiveIntegerField(default=0)
    capacity = models.PositiveIntegerField(default=1)
    price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    deposit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="TZS")
    needs_approval = models.BooleanField(default=False)
    open_to = models.CharField(max_length=10, default="members")
    lead_minutes = models.PositiveIntegerField(default=60)
    horizon_days = models.PositiveIntegerField(default=60)
    cancel_hours = models.PositiveIntegerField(default=24)
    resources = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, db_index=True, default="active")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "bookings_service"


class Resource(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=10, default="person")
    person_id = models.UUIDField(null=True, blank=True)
    time_zone = models.CharField(max_length=64, default="Africa/Dar_es_Salaam")
    hours = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, db_index=True, default="active")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "bookings_resource"


class Block(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    resource_id = models.UUIDField()
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    reason = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "bookings_block"
        indexes = [models.Index(fields=["resource_id", "starts_at"], name="bookings_block_when")]


class Booking(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    service_id = models.UUIDField(db_index=True)
    resource_id = models.UUIDField()
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    name = models.CharField(max_length=120, blank=True, default="")
    phone = models.CharField(max_length=40, blank=True, default="")
    seats = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=10, db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="TZS")
    payment_id = models.UUIDField(null=True, blank=True)
    paid = models.BooleanField(default=False)
    note = models.CharField(max_length=500, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "bookings_booking"
        indexes = [models.Index(fields=["resource_id", "starts_at"], name="bookings_booking_resource"),
                   models.Index(fields=["container_id", "starts_at"], name="bookings_booking_place")]
