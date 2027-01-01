from django.db import models

from siliconie.kernel import new_id


class Exam(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    examiner = models.UUIDField(db_index=True)
    title = models.CharField(max_length=160)
    subject = models.CharField(max_length=120, blank=True, default="")
    class_label = models.CharField(max_length=120, blank=True, default="")
    held_on = models.DateField(null=True, blank=True)
    questions = models.JSONField(default=list, blank=True)
    instructions = models.TextField(blank=True, default="")
    reg_prefix = models.CharField(max_length=32, blank=True, default="")
    reg_mask = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    removed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "marking_exam"


class Candidate(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    exam_id = models.UUIDField(db_index=True)
    exam_number = models.CharField(max_length=40)
    name = models.CharField(max_length=160, blank=True, default="")
    reg_number = models.CharField(max_length=40, blank=True, default="")
    removed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "marking_candidate"
        constraints = [models.UniqueConstraint(fields=["exam_id", "exam_number"], name="marking_number_once")]


class Script(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    exam_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField(db_index=True)
    candidate_id = models.UUIDField(null=True, blank=True)
    exam_number = models.CharField(max_length=40, blank=True, default="")
    exam_number_confidence = models.FloatField(null=True, blank=True)
    marks = models.JSONField(default=list, blank=True)
    total_read = models.CharField(max_length=20, null=True, blank=True)
    total_confidence = models.FloatField(null=True, blank=True)
    review = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, default="pending")
    source = models.CharField(max_length=60, default="hand")
    file = models.CharField(max_length=80, blank=True, default="")
    files = models.JSONField(default=list, blank=True)
    proposal = models.JSONField(default=dict, blank=True)
    added_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    removed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "marking_script"
