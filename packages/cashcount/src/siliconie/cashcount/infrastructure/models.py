from django.db import models

from siliconie.kernel import new_id


class Sheet(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=20)
    title = models.CharField(max_length=120)
    counted_on = models.DateField()
    currency = models.CharField(max_length=3, default="TZS")
    required_signoffs = models.PositiveIntegerField(default=2)
    status = models.CharField(max_length=12, db_index=True, default="draft")
    note = models.TextField(blank=True, default="")
    prepared_by = models.UUIDField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    signed_off_at = models.DateTimeField(null=True, blank=True)
    returned_reason = models.CharField(max_length=300, blank=True, default="")
    void_reason = models.CharField(max_length=300, blank=True, default="")
    voided_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "cashcount_sheet"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="cashcount_number_once")]


class Line(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    sheet_id = models.UUIDField(db_index=True)
    label = models.CharField(max_length=120)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    method = models.CharField(max_length=15, default="cash")
    target = models.CharField(max_length=60, blank=True, default="")
    target_id = models.CharField(max_length=60, blank=True, default="")
    denominations = models.JSONField(default=dict, blank=True)
    note = models.CharField(max_length=300, blank=True, default="")
    position = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "cashcount_line"


class Signoff(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    sheet_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField()
    signed_at = models.DateTimeField()
    note = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        db_table = "cashcount_signoff"
        constraints = [models.UniqueConstraint(fields=["sheet_id", "person_id"], name="cashcount_sign_once")]
