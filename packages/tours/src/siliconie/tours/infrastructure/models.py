from django.db import models

from siliconie.kernel import new_id


class Tour(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=160)
    slug = models.CharField(max_length=80)
    currency = models.CharField(max_length=3, default="USD")
    adult_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    child_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    summary = models.CharField(max_length=300, blank=True, default="")
    description = models.TextField(blank=True, default="")
    category = models.CharField(max_length=20, default="safari")
    region = models.CharField(max_length=120, blank=True, default="")
    destinations = models.JSONField(default=list, blank=True)
    duration_days = models.PositiveIntegerField(default=1)
    difficulty = models.CharField(max_length=10, default="easy")
    min_age = models.PositiveIntegerField(null=True, blank=True)
    group_max = models.PositiveIntegerField(default=12)
    booking_mode = models.CharField(max_length=10, default="request")
    inclusions = models.JSONField(default=list, blank=True)
    exclusions = models.JSONField(default=list, blank=True)
    itinerary = models.JSONField(default=list, blank=True)
    deposit_percent = models.PositiveIntegerField(default=30)
    balance_due_days = models.PositiveIntegerField(default=30)
    hold_hours = models.PositiveIntegerField(default=48)
    cancellation = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, db_index=True, default="draft")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "tours_tour"
        constraints = [models.UniqueConstraint(fields=["container_id", "slug"], name="tours_slug_once")]


class Departure(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    tour_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField(db_index=True)
    starts_on = models.DateField()
    ends_on = models.DateField()
    seats = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=10, default="scheduled")
    guide_id = models.UUIDField(null=True, blank=True)
    vehicle = models.CharField(max_length=120, blank=True, default="")
    notes = models.CharField(max_length=1000, blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "tours_departure"


class Booking(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    reference = models.CharField(max_length=20)
    tour_id = models.UUIDField()
    departure_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    adults = models.PositiveIntegerField()
    children = models.PositiveIntegerField(default=0)
    currency = models.CharField(max_length=3, default="USD")
    total = models.DecimalField(max_digits=14, decimal_places=2)
    deposit = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=10, db_index=True, default="requested")
    contact_name = models.CharField(max_length=120, blank=True, default="")
    contact_phone = models.CharField(max_length=30, blank=True, default="")
    contact_email = models.CharField(max_length=200, blank=True, default="")
    travellers = models.JSONField(default=list, blank=True)
    requests = models.TextField(blank=True, default="")
    policy = models.JSONField(default=list, blank=True)
    deposit_invoice = models.UUIDField(null=True, blank=True)
    deposit_token = models.CharField(max_length=80, blank=True, default="")
    balance_invoice = models.UUIDField(null=True, blank=True)
    balance_token = models.CharField(max_length=80, blank=True, default="")
    hold_until = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True, default="")
    cancel_reason = models.CharField(max_length=500, blank=True, default="")
    refunded = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    created_at = models.DateTimeField(null=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "tours_booking"
        constraints = [models.UniqueConstraint(fields=["container_id", "reference"], name="tours_reference_once")]
