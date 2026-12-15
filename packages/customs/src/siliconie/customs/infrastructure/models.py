from django.db import models

from siliconie.kernel import new_id

MONEY = {"max_digits": 16, "decimal_places": 2}
RATE = {"max_digits": 8, "decimal_places": 3}


class Rate(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    hs_prefix = models.CharField(max_length=10)
    duty = models.DecimalField(**RATE, default=0)
    excise = models.DecimalField(**RATE, default=0)
    vat = models.DecimalField(**RATE, default=0)
    label = models.CharField(max_length=120, blank=True)

    class Meta:
        db_table = "customs_rate"
        constraints = [models.UniqueConstraint(fields=["container_id", "hs_prefix"], name="customs_rate_once")]


class Declaration(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    client_id = models.UUIDField()
    direction = models.CharField(max_length=8)
    reference = models.CharField(max_length=60, blank=True)
    currency = models.CharField(max_length=3, default="TZS")
    lines = models.JSONField(default=list)
    freight = models.DecimalField(**MONEY, default=0)
    insurance = models.DecimalField(**MONEY, default=0)
    fee = models.DecimalField(**MONEY, default=0)
    duties = models.JSONField(default=dict)
    subject_type = models.CharField(max_length=80, blank=True)
    subject_id = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=12, default="draft")
    entry_number = models.CharField(max_length=40, blank=True)
    steps = models.JSONField(default=list)
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "customs_declaration"
        indexes = [models.Index(fields=["container_id", "id"], name="customs_declaration_agent"),
                   models.Index(fields=["client_id", "id"], name="customs_declaration_client")]
