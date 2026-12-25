from django.db import models

from siliconie.kernel import new_id


class QuoteRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=160)
    details = models.TextField(blank=True, default="")
    quantity = models.CharField(max_length=40, blank=True, default="")
    unit = models.CharField(max_length=20, blank=True, default="")
    needed_by = models.DateField(null=True, blank=True)
    contact_name = models.CharField(max_length=120, blank=True, default="")
    contact_phone = models.CharField(max_length=30, blank=True, default="")
    status = models.CharField(max_length=10, default="open")
    closed_reason = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "quotes_request"


class Quote(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=20)
    person_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=160)
    request_id = models.UUIDField(null=True, blank=True)
    lines = models.JSONField(default=list, blank=True)
    currency = models.CharField(max_length=3, default="TZS")
    total = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    deposit_percent = models.PositiveSmallIntegerField(default=0)
    deposit = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    valid_until = models.DateField(null=True, blank=True)
    terms = models.TextField(blank=True, default="")
    status = models.CharField(max_length=10, default="draft")
    made_by = models.UUIDField(null=True, blank=True)
    deposit_invoice = models.UUIDField(null=True, blank=True)
    deposit_token = models.CharField(max_length=80, blank=True, default="")
    balance_invoice = models.UUIDField(null=True, blank=True)
    balance_token = models.CharField(max_length=80, blank=True, default="")
    deposit_paid = models.BooleanField(default=False)
    note = models.CharField(max_length=400, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "quotes_quote"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="quotes_number_once")]
