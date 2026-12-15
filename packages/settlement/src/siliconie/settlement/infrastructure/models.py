from django.db import models

from siliconie.kernel import new_id


class Payout(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    payer = models.UUIDField(db_index=True)
    payee = models.UUIDField(db_index=True)
    currency = models.CharField(max_length=3)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    method = models.CharField(max_length=20)
    status = models.CharField(max_length=10, default="pending")
    reference = models.CharField(max_length=120, blank=True)
    note = models.CharField(max_length=300, blank=True)
    payment_id = models.UUIDField(null=True, blank=True, db_index=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField()
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "settlement_payout"


class Entry(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    payer = models.UUIDField(db_index=True)
    payee = models.UUIDField(db_index=True)
    currency = models.CharField(max_length=3)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    kind = models.CharField(max_length=60)
    source_type = models.CharField(max_length=80, blank=True)
    source_id = models.CharField(max_length=80, blank=True)
    memo = models.CharField(max_length=200, blank=True)
    payout = models.ForeignKey(Payout, null=True, blank=True, on_delete=models.SET_NULL, related_name="entries")
    created_at = models.DateTimeField()

    class Meta:
        db_table = "settlement_entry"
        constraints = [models.UniqueConstraint(fields=["source_type", "source_id", "kind"],
                                               condition=~models.Q(source_id=""), name="settlement_entry_once")]
