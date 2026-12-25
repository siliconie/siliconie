from django.db import models

from siliconie.kernel import new_id


class Property(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=12, default="apartments")
    address = models.CharField(max_length=300, blank=True, default="")
    note = models.TextField(blank=True, default="")
    status = models.CharField(max_length=10, default="active")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "rentals_property"


class Unit(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    property_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=80)
    rent = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    deposit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    bedrooms = models.PositiveIntegerField(default=0)
    note = models.TextField(blank=True, default="")
    status = models.CharField(max_length=12, db_index=True, default="vacant")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "rentals_unit"


class Lease(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    unit_id = models.UUIDField(db_index=True)
    starts_on = models.DateField()
    ends_on = models.DateField(null=True, blank=True)
    rent = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="TZS")
    deposit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    due_day = models.PositiveIntegerField(default=1)
    tenant_id = models.UUIDField(null=True, blank=True, db_index=True)
    tenant_name = models.CharField(max_length=120, blank=True, default="")
    tenant_phone = models.CharField(max_length=40, blank=True, default="")
    tenant_email = models.CharField(max_length=200, blank=True, default="")
    status = models.CharField(max_length=10, db_index=True, default="active")
    ended_on = models.DateField(null=True, blank=True)
    deposit_kept = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    deposit_returned = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    end_note = models.CharField(max_length=500, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "rentals_lease"


class Charge(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    lease_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=10)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    due_on = models.DateField()
    period = models.CharField(max_length=7, blank=True, default="")
    description = models.CharField(max_length=200, blank=True, default="")
    invoice_id = models.UUIDField(null=True, blank=True)
    invoice_token = models.CharField(max_length=100, blank=True, default="")
    status = models.CharField(max_length=10, db_index=True, default="billed")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "rentals_charge"
        constraints = [models.UniqueConstraint(fields=["lease_id", "period"], condition=models.Q(kind="rent"),
                                               name="rentals_rent_once_a_month")]
