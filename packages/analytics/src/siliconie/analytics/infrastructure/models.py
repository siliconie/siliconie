"""Analytics' tables. Raw events are kept for the platform's chosen days; the daily tables are kept for good."""
from __future__ import annotations

from django.db import models


class Event(models.Model):
    id = models.UUIDField(primary_key=True)
    at = models.DateTimeField()
    received_at = models.DateTimeField()
    kind = models.CharField(max_length=24)
    source = models.CharField(max_length=8)
    visitor = models.UUIDField(null=True)
    key = models.CharField(max_length=32, blank=True, default="")
    session = models.UUIDField(null=True)
    container_id = models.UUIDField(null=True)
    verified = models.BooleanField(default=False)
    route = models.CharField(max_length=200, blank=True, default="")
    component = models.CharField(max_length=120, blank=True, default="")
    subject_type = models.CharField(max_length=60, blank=True, default="")
    subject_id = models.CharField(max_length=64, blank=True, default="")
    value = models.DecimalField(max_digits=18, decimal_places=4, null=True)
    query = models.CharField(max_length=80, blank=True, default="")
    results = models.IntegerField(null=True)
    position = models.IntegerField(null=True)
    props = models.JSONField(default=dict)
    bot = models.BooleanField(default=False)

    class Meta:
        db_table = "analytics_event"
        indexes = [models.Index(fields=["at"]), models.Index(fields=["key", "at"]),
                   models.Index(fields=["visitor"]), models.Index(fields=["session"]),
                   models.Index(fields=["subject_type", "subject_id"]), models.Index(fields=["container_id", "at"])]


class Session(models.Model):
    id = models.UUIDField(primary_key=True)
    visitor = models.UUIDField()
    key = models.CharField(max_length=32, blank=True, default="")
    started_at = models.DateTimeField()
    last_seen_at = models.DateTimeField()
    entry_route = models.CharField(max_length=200, blank=True, default="")
    last_route = models.CharField(max_length=200, blank=True, default="")
    page_views = models.IntegerField(default=0)
    events = models.IntegerField(default=0)
    device = models.CharField(max_length=12, blank=True, default="")
    browser = models.CharField(max_length=12, blank=True, default="")
    os = models.CharField(max_length=12, blank=True, default="")
    language = models.CharField(max_length=8, blank=True, default="")
    bot = models.BooleanField(default=False)

    class Meta:
        db_table = "analytics_session"
        indexes = [models.Index(fields=["visitor"]), models.Index(fields=["key"]),
                   models.Index(fields=["started_at"])]


class Link(models.Model):
    visitor = models.UUIDField()
    person_id = models.UUIDField()
    key = models.CharField(max_length=32)
    first_at = models.DateTimeField()
    last_at = models.DateTimeField()

    class Meta:
        db_table = "analytics_link"
        constraints = [models.UniqueConstraint(fields=["visitor", "person_id"], name="analytics_link_unique")]
        indexes = [models.Index(fields=["person_id"])]


class Consent(models.Model):
    person_id = models.UUIDField(primary_key=True)
    level = models.CharField(max_length=16)
    at = models.DateTimeField()

    class Meta:
        db_table = "analytics_consent"


class Batch(models.Model):
    id = models.UUIDField(primary_key=True)
    received_at = models.DateTimeField()

    class Meta:
        db_table = "analytics_batch"
        indexes = [models.Index(fields=["received_at"])]


class ItemDay(models.Model):
    day = models.DateField()
    subject_type = models.CharField(max_length=60)
    subject_id = models.CharField(max_length=64)
    container_id = models.UUIDField(null=True)
    counts = models.JSONField(default=dict)
    visitors = models.IntegerField(default=0)
    revenue = models.DecimalField(max_digits=18, decimal_places=4, default=0)

    class Meta:
        db_table = "analytics_item_day"
        indexes = [models.Index(fields=["day"]), models.Index(fields=["container_id", "day"]),
                   models.Index(fields=["subject_type", "subject_id"])]


class SearchDay(models.Model):
    day = models.DateField()
    container_id = models.UUIDField(null=True)
    query = models.CharField(max_length=80)
    searches = models.IntegerField(default=0)
    zero_results = models.IntegerField(default=0)
    clicks = models.IntegerField(default=0)

    class Meta:
        db_table = "analytics_search_day"
        indexes = [models.Index(fields=["day"]), models.Index(fields=["container_id", "day"])]


class Pair(models.Model):
    subject_type = models.CharField(max_length=60)
    a = models.CharField(max_length=64)
    b = models.CharField(max_length=64)
    kind = models.CharField(max_length=8)
    score = models.FloatField(default=0)

    class Meta:
        db_table = "analytics_pair"
        indexes = [models.Index(fields=["subject_type", "a", "kind"])]


class Experiment(models.Model):
    id = models.UUIDField(primary_key=True)
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    variants = models.JSONField(default=list)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "analytics_experiment"
