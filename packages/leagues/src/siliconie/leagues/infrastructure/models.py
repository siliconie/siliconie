from django.db import models

from siliconie.kernel import new_id


class League(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=120)
    summary = models.TextField(blank=True, default="")
    kind = models.CharField(max_length=10)
    game_id = models.UUIDField(null=True, blank=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    max_entrants = models.PositiveIntegerField(default=0)
    fee = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="TZS")
    prizes = models.JSONField(default=list, blank=True)
    win_points = models.PositiveIntegerField(default=3)
    draw_points = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=10, db_index=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "leagues_league"


class Entry(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    league_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=80, blank=True, default="")
    status = models.CharField(max_length=10, db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    payment_id = models.UUIDField(null=True, blank=True)
    note = models.CharField(max_length=500, blank=True, default="")
    joined_at = models.DateTimeField(null=True)
    place = models.PositiveIntegerField(null=True, blank=True)
    prize = models.CharField(max_length=120, blank=True, default="")

    class Meta:
        db_table = "leagues_entry"
        constraints = [models.UniqueConstraint(fields=["league_id", "person_id"], name="leagues_entry_once")]


class Match(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    league_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField(db_index=True)
    home_id = models.UUIDField()
    away_id = models.UUIDField()
    round = models.PositiveIntegerField(default=1)
    at = models.DateTimeField(null=True, blank=True)
    home_score = models.PositiveIntegerField(null=True, blank=True)
    away_score = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=10)

    class Meta:
        db_table = "leagues_match"
