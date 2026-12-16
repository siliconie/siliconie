from django.db import models

from siliconie.kernel import new_id


class Claim(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    subject_type = models.CharField(max_length=80)
    subject_id = models.CharField(max_length=80)
    subject_label = models.CharField(max_length=120, blank=True)
    kind = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    currency = models.CharField(max_length=3)
    claimant_person = models.UUIDField(null=True, blank=True, db_index=True)
    claimant_place = models.UUIDField(null=True, blank=True, db_index=True)
    description = models.CharField(max_length=2000, blank=True)
    files = models.JSONField(default=list)
    status = models.CharField(max_length=10, default="open")
    approved_amount = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    decision = models.CharField(max_length=1000, blank=True)
    decided_by = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    paid_reference = models.CharField(max_length=120, blank=True)
    paid_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "claims_claim"
        indexes = [models.Index(fields=["container_id", "status", "-id"], name="claims_against"),
                   models.Index(fields=["subject_type", "subject_id"], name="claims_subject")]
