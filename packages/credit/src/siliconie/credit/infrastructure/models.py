from django.db import models
from django.db.models import Q


def money(**extra):
    return models.DecimalField(max_digits=18, decimal_places=2, **extra)


class Customer(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    container_id = models.UUIDField()
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20, blank=True, default="")
    email = models.CharField(max_length=254, blank=True, default="")
    notes = models.CharField(max_length=1000, blank=True, default="")
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    limit = money(default=0)
    balance = money(default=0)
    frozen = models.BooleanField(default=False)
    closed = models.BooleanField(default=False)
    owing_since = models.DateTimeField(null=True, blank=True)
    charged_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "credit_customer"
        indexes = [
            models.Index(fields=["container_id", "id"], name="credit_customer_place"),
            models.Index(fields=["container_id", "owing_since"], name="credit_customer_owing",
                         condition=Q(balance__gt=0)),
        ]
        constraints = [
            models.UniqueConstraint(fields=["container_id", "person_id"], name="credit_customer_person",
                                    condition=Q(person_id__isnull=False)),
            models.CheckConstraint(condition=Q(limit__gte=0), name="credit_customer_limit"),
        ]


class Movement(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    container_id = models.UUIDField()
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="movements", db_index=False)
    kind = models.CharField(max_length=12)
    delta = money()
    balance = money()
    note = models.CharField(max_length=300, blank=True, default="")
    method = models.CharField(max_length=20, blank=True, default="")
    source = models.CharField(max_length=60, blank=True, default="")
    reference = models.CharField(max_length=64, blank=True, default="")
    against = models.UUIDField(null=True, blank=True)
    entry_id = models.UUIDField(null=True, blank=True)
    payment_id = models.UUIDField(null=True, blank=True, unique=True)
    undoes = models.UUIDField(null=True, blank=True, unique=True)
    undone_by = models.UUIDField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "credit_movement"
        indexes = [models.Index(fields=["customer", "id"], name="credit_movement_customer")]
        constraints = [
            # a package's sale is charged once
            models.UniqueConstraint(fields=["container_id", "source", "reference"], name="credit_movement_once",
                                    condition=~Q(source="")),
        ]


class Repayment(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    container_id = models.UUIDField()
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="repayments", db_index=False)
    amount = money()
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=10)
    payment_id = models.UUIDField(null=True, blank=True)
    failure = models.CharField(max_length=300, blank=True, default="")
    asked_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "credit_repayment"
        indexes = [models.Index(fields=["customer", "status"], name="credit_repayment_waiting")]
