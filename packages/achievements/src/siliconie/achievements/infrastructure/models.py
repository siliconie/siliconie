from django.db import models

from siliconie.kernel import new_id


class Badge(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=500, blank=True, default="")
    icon = models.CharField(max_length=300, blank=True, default="")
    rule = models.CharField(max_length=10)
    value = models.PositiveIntegerField(default=0)
    reason = models.CharField(max_length=60, blank=True, default="")
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "achievements_badge"
        constraints = [models.UniqueConstraint(fields=["container_id", "code"], name="achievements_badge_code")]


class Progress(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    xp = models.PositiveIntegerField(default=0)
    level = models.PositiveSmallIntegerField(default=1)
    streak = models.PositiveIntegerField(default=0)
    best_streak = models.PositiveIntegerField(default=0)
    last_day = models.DateField(null=True, blank=True)
    counts = models.JSONField(default=dict)

    class Meta:
        db_table = "achievements_progress"
        constraints = [models.UniqueConstraint(fields=["container_id", "person_id"], name="achievements_progress_once")]


class Award(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    xp = models.IntegerField()
    reason = models.CharField(max_length=60)
    key = models.CharField(max_length=160)
    at = models.DateTimeField(null=True)
    by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "achievements_award"
        constraints = [models.UniqueConstraint(fields=["container_id", "person_id", "key"],
                                               name="achievements_award_once")]


class Earned(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    badge = models.ForeignKey(Badge, on_delete=models.PROTECT, related_name="+")
    person_id = models.UUIDField(db_index=True)
    at = models.DateTimeField(null=True)
    by = models.UUIDField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        db_table = "achievements_earned"
        constraints = [models.UniqueConstraint(fields=["badge", "person_id"], name="achievements_earned_once")]
