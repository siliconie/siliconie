from django.db import models

from siliconie.kernel import new_id


class Question(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=12)
    prompt = models.TextField()
    options = models.JSONField(default=list)
    key = models.JSONField(default=dict)
    points = models.DecimalField(max_digits=7, decimal_places=2)
    difficulty = models.PositiveSmallIntegerField(default=3)
    tags = models.JSONField(default=list)
    explanation = models.TextField(blank=True, default="")
    media = models.JSONField(default=dict)
    status = models.CharField(max_length=10, db_index=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    changed_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "questions_question"


class Pool(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=80)
    description = models.TextField(blank=True, default="")
    questions = models.JSONField(default=list)
    tags = models.JSONField(default=list)
    kinds = models.JSONField(default=list)
    lowest = models.PositiveSmallIntegerField(default=1)
    highest = models.PositiveSmallIntegerField(default=5)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "questions_pool"
