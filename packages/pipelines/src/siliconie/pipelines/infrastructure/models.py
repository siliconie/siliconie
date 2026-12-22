from django.db import models

from siliconie.kernel import new_id


class Pipeline(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=100)
    purpose = models.CharField(max_length=40, blank=True, default="")
    currency = models.CharField(max_length=3, blank=True, default="")
    archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "pipelines_pipeline"


class Stage(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    pipeline = models.ForeignKey(Pipeline, on_delete=models.CASCADE, related_name="+")
    name = models.CharField(max_length=60)
    position = models.PositiveIntegerField()
    kind = models.CharField(max_length=4)
    odds = models.PositiveSmallIntegerField(default=0)
    stale_days = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        db_table = "pipelines_stage"


class Card(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    pipeline = models.ForeignKey(Pipeline, on_delete=models.PROTECT, related_name="+")
    stage = models.ForeignKey(Stage, on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=200)
    status = models.CharField(max_length=4)
    amount = models.DecimalField(max_digits=17, decimal_places=2, null=True, blank=True)
    odds = models.PositiveSmallIntegerField(null=True, blank=True)
    close_on = models.DateField(null=True, blank=True)
    owner_id = models.UUIDField(null=True, blank=True)
    subject_type = models.CharField(max_length=100, blank=True, default="")
    subject_id = models.CharField(max_length=100, blank=True, default="")
    source = models.CharField(max_length=60, blank=True, default="")
    note = models.TextField(blank=True, default="")
    lost_reason = models.CharField(max_length=500, blank=True, default="")
    rank = models.FloatField(default=0)
    came_from_id = models.UUIDField(null=True, blank=True)
    went_to_id = models.UUIDField(null=True, blank=True)
    entered_at = models.DateTimeField(null=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "pipelines_card"
        indexes = [models.Index(fields=["stage", "rank"], name="pipelines_card_in_stage"),
                   models.Index(fields=["subject_type", "subject_id"], name="pipelines_card_by_subject"),
                   models.Index(fields=["owner_id", "status"], name="pipelines_card_by_owner")]


class Move(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="+")
    from_stage_id = models.UUIDField(null=True, blank=True)
    to_stage_id = models.UUIDField()
    by = models.UUIDField(null=True, blank=True, db_index=True)
    at = models.DateTimeField()

    class Meta:
        db_table = "pipelines_move"
