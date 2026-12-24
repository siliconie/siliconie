from django.db import models

from siliconie.kernel import new_id


class Game(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=120)
    summary = models.TextField(blank=True, default="")
    picture = models.CharField(max_length=500, blank=True, default="")
    items = models.JSONField(default=list, blank=True)
    pool_id = models.UUIDField(null=True, blank=True)
    count = models.PositiveIntegerField(default=10)
    seconds = models.PositiveIntegerField(default=20)
    lives = models.PositiveIntegerField(default=3)
    points = models.PositiveIntegerField(default=100)
    speed_bonus = models.BooleanField(default=True)
    plays = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, db_index=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    opened_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "games_game"


class Run(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    game_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    questions = models.JSONField(default=list)
    answers = models.JSONField(default=list, blank=True)
    index = models.PositiveIntegerField(default=0)
    lives_left = models.IntegerField(null=True, blank=True)
    score = models.IntegerField(default=0)
    correct = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, db_index=True)
    started_at = models.DateTimeField(null=True)
    asked_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    seconds_taken = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "games_run"
        indexes = [models.Index(fields=["game_id", "person_id", "status"], name="games_run_player")]
