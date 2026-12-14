from django.db import models

from siliconie.kernel import new_id


class Milestone(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    subject_type = models.CharField(max_length=60)
    subject_id = models.CharField(max_length=64)
    container_id = models.UUIDField(db_index=True)
    code = models.CharField(max_length=40)
    note = models.CharField(max_length=500, blank=True)
    by = models.UUIDField(null=True, blank=True, db_index=True)
    at = models.DateTimeField()
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "tracking_milestone"
        indexes = [models.Index(fields=["subject_type", "subject_id", "at"], name="tracking_milestone_subject")]


class Position(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    subject_type = models.CharField(max_length=60)
    subject_id = models.CharField(max_length=64)
    container_id = models.UUIDField(db_index=True)
    lat = models.FloatField()
    lng = models.FloatField()
    by = models.UUIDField(null=True, blank=True, db_index=True)
    accuracy_m = models.FloatField(null=True, blank=True)
    at = models.DateTimeField()

    class Meta:
        db_table = "tracking_position"
        indexes = [models.Index(fields=["subject_type", "subject_id", "at"], name="tracking_position_subject")]
