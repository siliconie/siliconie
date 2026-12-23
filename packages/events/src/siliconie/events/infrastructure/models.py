from django.db import models

from siliconie.kernel import new_id


class Event(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    kind = models.CharField(max_length=40, blank=True, default="")
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    venue = models.CharField(max_length=300, blank=True, default="")
    online_url = models.CharField(max_length=500, blank=True, default="")
    capacity = models.PositiveIntegerField(null=True, blank=True)
    visibility = models.CharField(max_length=10)
    status = models.CharField(max_length=10, db_index=True)
    reason = models.CharField(max_length=500, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "events_event"


class TicketType(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="+")
    name = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="TZS")
    quantity = models.PositiveIntegerField(null=True, blank=True)
    per_order = models.PositiveSmallIntegerField(default=10)
    sales_start = models.DateTimeField(null=True, blank=True)
    sales_end = models.DateTimeField(null=True, blank=True)
    description = models.CharField(max_length=1000, blank=True, default="")
    position = models.PositiveSmallIntegerField(default=0)
    on_sale = models.BooleanField(default=True)

    class Meta:
        db_table = "events_ticket_type"


class Registration(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="+")
    ticket_type = models.ForeignKey(TicketType, on_delete=models.PROTECT, related_name="+")
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    name = models.CharField(max_length=200, blank=True, default="")
    seats = models.PositiveSmallIntegerField(default=1)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="TZS")
    status = models.CharField(max_length=10, db_index=True)
    payment_id = models.UUIDField(null=True, blank=True)
    checked_in = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(null=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        db_table = "events_registration"
