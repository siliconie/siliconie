"""Surfacing's tables. A listing keeps a full-text document (title first, then its category, brand and tags, then
its summary) and its words, for typo-tolerant matching where PostgreSQL's pg_trgm is available."""
from __future__ import annotations

from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.db import models


class Listing(models.Model):
    id = models.UUIDField(primary_key=True)
    container_id = models.UUIDField(db_index=True)
    source_type = models.CharField(max_length=60)
    source_id = models.CharField(max_length=100)
    status = models.CharField(max_length=12, default="draft")
    title = models.CharField(max_length=200, blank=True, default="")
    kind = models.CharField(max_length=40, blank=True, default="")
    summary = models.TextField(blank=True, default="")
    pictures = models.JSONField(default=list, blank=True)
    media = models.JSONField(default=list, blank=True)
    branding = models.JSONField(default=list, blank=True)
    currency = models.CharField(max_length=3, blank=True, default="")
    price = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    price_to = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    category = models.JSONField(default=list, blank=True)
    category_key = models.CharField(max_length=500, blank=True, default="", db_index=True)
    tags = models.JSONField(default=list, blank=True)
    brand = models.CharField(max_length=100, blank=True, default="")
    unit = models.CharField(max_length=40, blank=True, default="")
    barcode = models.CharField(max_length=64, blank=True, default="")
    attributes = models.JSONField(default=dict, blank=True)
    available = models.BooleanField(null=True, blank=True)
    link = models.CharField(max_length=300, blank=True, default="")
    action = models.JSONField(default=dict, blank=True)
    group_key = models.CharField(max_length=400, blank=True, default="", db_index=True)
    city = models.CharField(max_length=80, blank=True, default="")
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    engagement = models.FloatField(default=0)
    rating = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    ratings = models.IntegerField(default=0)
    views = models.BigIntegerField(default=0)
    reason = models.CharField(max_length=500, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)
    published_at = models.DateTimeField(null=True, db_index=True)
    document = SearchVectorField(null=True)
    words = models.TextField(blank=True, default="")

    class Meta:
        app_label = "siliconie_surfacing"
        db_table = "surfacing_listing"
        constraints = [models.UniqueConstraint(fields=["source_type", "source_id"], name="surfacing_listing_source")]
        indexes = [GinIndex(fields=["document"], name="surfacing_listing_document"),
                   models.Index(fields=["status", "published_at"], name="surfacing_listing_live")]


class Publication(models.Model):
    id = models.UUIDField(primary_key=True)
    listing_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField(db_index=True)
    space = models.CharField(max_length=40)
    scope = models.CharField(max_length=40, blank=True, default="")
    by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        app_label = "siliconie_surfacing"
        db_table = "surfacing_publication"
        constraints = [models.UniqueConstraint(fields=["listing_id", "space", "scope"],
                                               name="surfacing_publication_once")]
        indexes = [models.Index(fields=["space", "scope"], name="surfacing_publication_space")]


class Storefront(models.Model):
    container_id = models.UUIDField(primary_key=True)
    name = models.CharField(max_length=120, blank=True, default="")
    about = models.TextField(blank=True, default="")
    picture = models.CharField(max_length=40, blank=True, default="")
    media = models.JSONField(default=list, blank=True)
    city = models.CharField(max_length=80, blank=True, default="")
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        app_label = "siliconie_surfacing"
        db_table = "surfacing_storefront"


class Collection(models.Model):
    id = models.UUIDField(primary_key=True)
    container_id = models.UUIDField(null=True, blank=True, db_index=True)
    title = models.CharField(max_length=120)
    about = models.TextField(blank=True, default="")
    listings = ArrayField(models.UUIDField(), default=list, blank=True)
    active = models.BooleanField(default=True)
    position = models.IntegerField(default=0)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        app_label = "siliconie_surfacing"
        db_table = "surfacing_collection"
        indexes = [GinIndex(fields=["listings"], name="surfacing_collection_listings")]


class Promotion(models.Model):
    id = models.UUIDField(primary_key=True)
    listing_id = models.UUIDField(db_index=True)
    space = models.CharField(max_length=40)
    scope = models.CharField(max_length=40, blank=True, default="")
    starts_at = models.DateTimeField(null=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    position = models.IntegerField(default=0)
    note = models.CharField(max_length=300, blank=True, default="")
    by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        app_label = "siliconie_surfacing"
        db_table = "surfacing_promotion"
        indexes = [models.Index(fields=["space", "scope"], name="surfacing_promotion_space")]
