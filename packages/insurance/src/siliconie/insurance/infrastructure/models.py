from django.db import models

from siliconie.kernel import new_id


class Scheme(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=10, default="private")
    code = models.CharField(max_length=40, blank=True, default="")
    contact = models.CharField(max_length=200, blank=True, default="")
    currency = models.CharField(max_length=3, default="TZS")
    active = models.BooleanField(default=True)
    copay_percent = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "insurance_scheme"


class Cover(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    patient_id = models.UUIDField(db_index=True)
    scheme_id = models.UUIDField()
    member_number = models.CharField(max_length=40)
    holder = models.CharField(max_length=160, blank=True, default="")
    valid_from = models.DateField(null=True, blank=True)
    valid_to = models.DateField(null=True, blank=True)
    active = models.BooleanField(default=True)
    copay_percent = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        db_table = "insurance_cover"
        constraints = [models.UniqueConstraint(fields=["scheme_id", "member_number"], name="insurance_member_once")]


class Claim(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=20)
    visit_id = models.UUIDField(db_index=True)
    patient_id = models.UUIDField(db_index=True)
    cover_id = models.UUIDField()
    scheme_id = models.UUIDField(db_index=True)
    currency = models.CharField(max_length=3)
    items = models.JSONField(default=list)
    total = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=16, default="draft", db_index=True)
    approved = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True, default="")
    reference = models.CharField(max_length=60, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    paid_reference = models.CharField(max_length=60, blank=True, default="")

    class Meta:
        db_table = "insurance_claim"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="insurance_number_once")]


class Counter(models.Model):
    container_id = models.UUIDField()
    year = models.PositiveIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "insurance_counter"
        constraints = [models.UniqueConstraint(fields=["container_id", "year"], name="insurance_counter_once")]


class Bill(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    visit_id = models.UUIDField(unique=True)
    patient_id = models.UUIDField(db_index=True)
    currency = models.CharField(max_length=3)
    lines = models.JSONField(default=list)
    total = models.DecimalField(max_digits=16, decimal_places=2)
    scheme_share = models.DecimalField(max_digits=16, decimal_places=2)
    patient_share = models.DecimalField(max_digits=16, decimal_places=2)
    copay_percent = models.PositiveSmallIntegerField(default=0)
    cover_id = models.UUIDField(null=True, blank=True)
    claim_id = models.UUIDField(null=True, blank=True)
    invoice_id = models.UUIDField(null=True, blank=True)
    invoice_token = models.CharField(max_length=80, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "insurance_bill"
