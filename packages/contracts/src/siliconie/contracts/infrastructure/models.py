from django.db import models

from siliconie.kernel import new_id

MONEY = {"max_digits": 24, "decimal_places": 2, "default": 0}
PERCENT = {"max_digits": 5, "decimal_places": 2, "default": 0}


class Contract(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    title = models.CharField(max_length=300)
    bill_id = models.UUIDField()
    currency = models.CharField(max_length=3)
    place_id = models.UUIDField(null=True, blank=True, db_index=True)
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    reference = models.CharField(max_length=60, blank=True, default="")
    description = models.TextField(blank=True, default="")
    source_type = models.CharField(max_length=100, blank=True, default="")
    source_id = models.CharField(max_length=100, blank=True, default="")
    version_id = models.UUIDField(null=True, blank=True)
    offer_id = models.UUIDField(null=True, blank=True)
    sum = models.DecimalField(**MONEY)
    vat_rate = models.DecimalField(**PERCENT)
    retention_rate = models.DecimalField(**PERCENT)
    retention_limit = models.DecimalField(**PERCENT)
    release_rate = models.DecimalField(**PERCENT)
    advance_rate = models.DecimalField(**PERCENT)
    recovery_rate = models.DecimalField(**PERCENT)
    damages_per_day = models.DecimalField(**MONEY)
    damages_limit = models.DecimalField(**PERCENT)
    payment_days = models.PositiveSmallIntegerField(default=28)
    defects_days = models.PositiveSmallIntegerField(default=365)
    remeasured = models.BooleanField(default=False)
    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)
    documents = models.JSONField(default=list)
    status = models.CharField(max_length=12)
    reason = models.CharField(max_length=2000, blank=True, default="")
    advance = models.DecimalField(**MONEY)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField()
    sent_at = models.DateTimeField(null=True, blank=True)
    signed_by = models.UUIDField(null=True, blank=True)
    signed_at = models.DateTimeField(null=True, blank=True)
    completed_on = models.DateField(null=True, blank=True)
    defects_until = models.DateField(null=True, blank=True)
    ended_on = models.DateField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "contracts_contract"
        constraints = [models.UniqueConstraint(fields=["container_id", "reference"],
                                               condition=~models.Q(reference=""), name="contracts_contract_reference"),
                       models.UniqueConstraint(fields=["source_type", "source_id"],
                                               condition=~models.Q(source_id=""), name="contracts_contract_source")]
        indexes = [models.Index(fields=["container_id", "status", "id"], name="contracts_contract_place")]


class Change(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    contract = models.ForeignKey(Contract, on_delete=models.PROTECT, related_name="+")
    container_id = models.UUIDField()
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    reason = models.TextField()
    version_id = models.UUIDField(null=True, blank=True)
    days = models.PositiveSmallIntegerField(default=0)
    before = models.DecimalField(**MONEY)
    after = models.DecimalField(**MONEY)
    status = models.CharField(max_length=10)
    answer = models.CharField(max_length=2000, blank=True, default="")
    proposed_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "contracts_change"
        constraints = [models.UniqueConstraint(fields=["contract", "number"], name="contracts_change_number"),
                       models.UniqueConstraint(fields=["contract"], name="contracts_change_one_open",
                                               condition=models.Q(status__in=["proposed", "offered"]))]


class Certificate(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    contract = models.ForeignKey(Contract, on_delete=models.PROTECT, related_name="+")
    container_id = models.UUIDField()
    number = models.PositiveIntegerField()
    kind = models.CharField(max_length=10)
    status = models.CharField(max_length=10)
    measurement_id = models.UUIDField(null=True, blank=True)
    by_contractor = models.BooleanField(default=False)
    claimed = models.DecimalField(max_digits=30, decimal_places=2, null=True, blank=True)
    claim = models.JSONField(default=dict)
    note = models.CharField(max_length=4000, blank=True, default="")
    documents = models.JSONField(default=list)
    valued_on = models.DateField(null=True, blank=True)
    damages = models.DecimalField(**MONEY)
    deductions = models.JSONField(default=list)
    remarks = models.CharField(max_length=4000, blank=True, default="")
    reason = models.CharField(max_length=2000, blank=True, default="")
    statement = models.JSONField(default=dict)
    payable = models.DecimalField(**MONEY)
    paid = models.DecimalField(**MONEY)
    invoice_id = models.UUIDField(null=True, blank=True)
    due_on = models.DateField(null=True, blank=True)
    valued_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField()
    submitted_at = models.DateTimeField(null=True, blank=True)
    certified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "contracts_certificate"
        constraints = [
            models.UniqueConstraint(fields=["contract", "number"], name="contracts_certificate_number"),
            models.UniqueConstraint(fields=["contract"], name="contracts_certificate_one_open",
                                    condition=~models.Q(status="certified")),
            models.CheckConstraint(condition=models.Q(paid__gte=0), name="contracts_certificate_paid")]


class Payment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    contract = models.ForeignKey(Contract, on_delete=models.PROTECT, related_name="+")
    certificate = models.ForeignKey(Certificate, on_delete=models.PROTECT, related_name="+")
    amount = models.DecimalField(**MONEY)
    paid_on = models.DateField()
    kind = models.CharField(max_length=10)
    method = models.CharField(max_length=60, blank=True, default="")
    reference = models.CharField(max_length=120, blank=True, default="")
    recorded_by = models.UUIDField(null=True, blank=True)
    billed_id = models.UUIDField(null=True, blank=True, unique=True)
    online = models.BooleanField(default=False)
    created_at = models.DateTimeField()
    void_reason = models.CharField(max_length=1000, blank=True, default="")
    voided_by = models.UUIDField(null=True, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "contracts_payment"
