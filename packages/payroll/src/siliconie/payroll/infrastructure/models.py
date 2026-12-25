from django.db import models

from siliconie.kernel import new_id


class Deduction(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=10)
    basis = models.CharField(max_length=10, default="gross")
    rate = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    amount = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    bands = models.JSONField(default=list)
    before_tax = models.BooleanField(default=False)
    employer = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    position = models.IntegerField(default=0)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "payroll_deduction"


class Run(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    start_on = models.DateField()
    end_on = models.DateField()
    pay_on = models.DateField()
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=10)
    people = models.JSONField(default=list)
    gross = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    deductions = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    employer = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    net = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    prepared_by = models.UUIDField(null=True, blank=True)
    prepared_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.UUIDField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    paid_on = models.DateField(null=True, blank=True)
    reference = models.CharField(max_length=200, blank=True, default="")
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "payroll_run"


class Payslip(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    run_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    currency = models.CharField(max_length=3)
    lines = models.JSONField(default=list)
    gross = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    taxable = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    deductions = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    employer = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    net = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    left_out = models.JSONField(default=list)
    payout = models.CharField(max_length=10, blank=True, default="")
    payment_id = models.UUIDField(null=True, blank=True)
    payout_reference = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "payroll_payslip"


class PayTo(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    method = models.CharField(max_length=20)
    account = models.CharField(max_length=100)
    network = models.CharField(max_length=40, blank=True, default="")
    name = models.CharField(max_length=120, blank=True, default="")
    updated_by = models.UUIDField(null=True, blank=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "payroll_pay_to"
        constraints = [models.UniqueConstraint(fields=["container_id", "person_id"], name="payroll_pay_to_once")]
