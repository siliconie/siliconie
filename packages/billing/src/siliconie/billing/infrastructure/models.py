from django.db import models
from django.db.models import Q

from siliconie.kernel.ids import new_id

MONEY = {"max_digits": 18, "decimal_places": 2}


class Invoice(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    number = models.CharField(max_length=40, blank=True, default="")
    status = models.CharField(max_length=16, default="draft")
    currency = models.CharField(max_length=3, blank=True, default="")
    lines = models.JSONField(default=list, blank=True)
    subtotal = models.DecimalField(**MONEY, default=0)
    tax_total = models.DecimalField(**MONEY, default=0)
    discount = models.DecimalField(**MONEY, default=0)
    discount_note = models.CharField(max_length=200, blank=True, default="")
    total = models.DecimalField(**MONEY, default=0)
    amount_paid = models.DecimalField(**MONEY, default=0)
    waived = models.DecimalField(**MONEY, default=0)
    customer_id = models.UUIDField(null=True, blank=True)
    customer_place = models.UUIDField(null=True, blank=True)
    managed = models.BooleanField(default=False)
    customer_name = models.CharField(max_length=160, blank=True, default="")
    customer_email = models.CharField(max_length=200, blank=True, default="")
    customer_phone = models.CharField(max_length=32, blank=True, default="")
    issue_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    terms = models.TextField(blank=True, default="")
    schedule = models.JSONField(default=list, blank=True)
    source_type = models.CharField(max_length=60, blank=True, default="")
    source_id = models.CharField(max_length=64, blank=True, default="")
    token = models.CharField(max_length=40, blank=True, default="")
    created_by = models.UUIDField()
    issued_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "billing_invoice"
        indexes = [
            models.Index(fields=["container_id", "status"], name="billing_invoice_place"),
            models.Index(fields=["customer_id"], name="billing_invoice_customer"),
            models.Index(fields=["customer_place"], name="billing_invoice_received"),
            models.Index(fields=["source_type", "source_id"], name="billing_invoice_source"),
            models.Index(fields=["token"], name="billing_invoice_token"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["container_id", "number"], condition=~Q(number=""),
                                    name="billing_invoice_number"),
        ]


class Instalment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    invoice_id = models.UUIDField()
    seq = models.PositiveIntegerField()
    label = models.CharField(max_length=80)
    due_date = models.DateField()
    amount = models.DecimalField(**MONEY)
    paid = models.DecimalField(**MONEY, default=0)
    status = models.CharField(max_length=16, default="pending")
    reminded_at = models.DateTimeField(null=True, blank=True)
    overdue_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "billing_instalment"
        indexes = [models.Index(fields=["invoice_id", "seq"], name="billing_instalment_invoice")]


class Payment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    invoice_id = models.UUIDField()
    container_id = models.UUIDField()
    instalment_id = models.UUIDField(null=True, blank=True)
    amount = models.DecimalField(**MONEY)
    currency = models.CharField(max_length=3)
    method = models.CharField(max_length=20)
    status = models.CharField(max_length=16)
    payment_id = models.UUIDField(null=True, blank=True)
    reference = models.CharField(max_length=120, blank=True, default="")
    note = models.CharField(max_length=1000, blank=True, default="")
    payer_name = models.CharField(max_length=120, blank=True, default="")
    payer_id = models.UUIDField(null=True, blank=True)
    recorded_by = models.UUIDField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.UUIDField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    reconciled_at = models.DateTimeField(null=True, blank=True)
    failure = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "billing_payment"
        indexes = [
            models.Index(fields=["invoice_id", "created_at"], name="billing_payment_invoice"),
            models.Index(fields=["container_id", "status"], name="billing_payment_place"),
            models.Index(fields=["payer_id"], name="billing_payment_payer"),
        ]
        constraints = [models.CheckConstraint(condition=Q(amount__gt=0), name="billing_payment_amount")]


class Sequence(models.Model):
    """The last invoice number given in a place each year."""

    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "billing_sequence"
        constraints = [models.UniqueConstraint(fields=["container_id", "year"], name="billing_sequence_year")]
