from django.db import models

from siliconie.kernel import new_id


class Rule(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    basis = models.CharField(max_length=60)
    basis_value = models.CharField(max_length=60)
    percent = models.DecimalField(max_digits=5, decimal_places=2)
    effective_from = models.DateField()
    applies_to = models.CharField(max_length=12, default="children")
    effective_to = models.DateField(null=True, blank=True)
    due_days = models.PositiveIntegerField(default=15)
    active = models.BooleanField(default=True)
    note = models.CharField(max_length=500, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "remittances_rule"


class Remittance(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    recipient_id = models.UUIDField(db_index=True)
    month = models.DateField()
    currency = models.CharField(max_length=3, default="TZS")
    total_due = models.DecimalField(max_digits=16, decimal_places=2)
    due_on = models.DateField()
    status = models.CharField(max_length=12, db_index=True, default="draft")
    lines = models.JSONField(default=list, blank=True)
    prepared_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    submitted_by = models.UUIDField(null=True, blank=True)
    paid_amount = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    paid_on = models.DateField(null=True, blank=True)
    method = models.CharField(max_length=15, blank=True, default="")
    reference = models.CharField(max_length=120, blank=True, default="")
    submit_note = models.CharField(max_length=500, blank=True, default="")
    received_amount = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    responded_by = models.UUIDField(null=True, blank=True)
    response_note = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        db_table = "remittances_remittance"
        constraints = [models.UniqueConstraint(
            fields=["container_id", "recipient_id", "month"], condition=~models.Q(status="cancelled"),
            name="remittances_one_open_a_month")]
