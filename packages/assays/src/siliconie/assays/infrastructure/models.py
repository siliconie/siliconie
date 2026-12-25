from django.db import models

from siliconie.kernel import new_id


class Assay(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    subject_type = models.CharField(max_length=60, blank=True, default="")
    subject_id = models.UUIDField(null=True, blank=True, db_index=True)
    subject_label = models.CharField(max_length=160)
    source = models.CharField(max_length=10, default="declared")
    results = models.JSONField(default=list, blank=True)
    lab_name = models.CharField(max_length=160, blank=True, default="")
    sample_ref = models.CharField(max_length=80, blank=True, default="")
    sampled_on = models.DateField(null=True, blank=True)
    reported_on = models.DateField(null=True, blank=True)
    report_file = models.CharField(max_length=80, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    status = models.CharField(max_length=10, default="recorded")
    recorded_by = models.UUIDField(null=True, blank=True)
    checked_by = models.UUIDField(null=True, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    check_note = models.CharField(max_length=500, blank=True, default="")
    withdrawn_reason = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "assays_assay"
