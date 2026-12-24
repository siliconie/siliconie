from django.db import models

from siliconie.kernel import new_id


class Scale(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=60)
    bands = models.JSONField(default=list)
    default = models.BooleanField(default=False)

    class Meta:
        db_table = "gradebook_scale"


class Assessment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    class_id = models.UUIDField(db_index=True)
    subject_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=12)
    out_of = models.DecimalField(max_digits=7, decimal_places=2)
    weight = models.DecimalField(max_digits=6, decimal_places=2)
    period_id = models.UUIDField(null=True, blank=True, db_index=True)
    held_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "gradebook_assessment"


class Score(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="+")
    student_id = models.UUIDField(db_index=True)
    marks = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    absent = models.BooleanField(default=False)
    comment = models.CharField(max_length=300, blank=True, default="")
    by = models.UUIDField(null=True, blank=True)
    at = models.DateTimeField(null=True)

    class Meta:
        db_table = "gradebook_score"
        constraints = [models.UniqueConstraint(fields=["assessment", "student_id"], name="gradebook_score_once")]
