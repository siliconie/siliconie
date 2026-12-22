from django.db import models

from siliconie.kernel import new_id


class Cycle(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    start_on = models.DateField()
    end_on = models.DateField()
    due_on = models.DateField()
    status = models.CharField(max_length=10)
    kinds = models.JSONField(default=list)
    questions = models.JSONField(default=list)
    scale = models.PositiveSmallIntegerField(default=5)
    people = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(null=True)
    opened_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "appraisals_cycle"


class Review(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    cycle = models.ForeignKey(Cycle, on_delete=models.CASCADE, related_name="+")
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=10)
    reviewer_id = models.UUIDField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=10)
    answers = models.JSONField(default=dict, blank=True)
    rating = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    goals = models.JSONField(default=list, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    response = models.CharField(max_length=4000, blank=True, default="")
    acknowledged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "appraisals_review"


class Feedback(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    from_id = models.UUIDField(db_index=True)
    to_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=12)
    text = models.CharField(max_length=2000, blank=True, default="")
    to_manager = models.BooleanField(default=False)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "appraisals_feedback"


class Plan(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    manager_id = models.UUIDField(null=True, blank=True, db_index=True)
    reason = models.CharField(max_length=4000)
    start_on = models.DateField()
    end_on = models.DateField()
    items = models.JSONField(default=list)
    status = models.CharField(max_length=10)
    outcome = models.CharField(max_length=4000, blank=True, default="")
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "appraisals_plan"
