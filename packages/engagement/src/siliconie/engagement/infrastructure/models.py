from django.db import models

from siliconie.kernel.ids import new_id


class _Engagement(models.Model):
    """Who did something with which target, in the target's place."""

    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    target_type = models.CharField(max_length=64)
    target_id = models.CharField(max_length=128)
    person_id = models.UUIDField()
    created_at = models.DateTimeField(null=True)

    class Meta:
        abstract = True


class Reaction(_Engagement):
    kind = models.CharField(max_length=10)
    value = models.CharField(max_length=64)

    class Meta:
        db_table = "engagement_reaction"
        constraints = [models.UniqueConstraint(fields=["target_type", "target_id", "person_id", "kind", "value"],
                                               name="engagement_reaction_once")]
        indexes = [models.Index(fields=["target_type", "target_id", "id"], name="engagement_reaction_target"),
                   models.Index(fields=["person_id", "id"], name="engagement_reaction_person")]


class Rating(_Engagement):
    value = models.PositiveSmallIntegerField()
    review = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(null=True)
    criteria = models.JSONField(default=dict)
    reply = models.TextField(blank=True, default="")
    replied_by = models.UUIDField(null=True, blank=True)
    replied_at = models.DateTimeField(null=True, blank=True)
    hidden = models.BooleanField(default=False)
    hidden_reason = models.CharField(max_length=300, blank=True, default="")
    hidden_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "engagement_rating"
        constraints = [models.UniqueConstraint(fields=["target_type", "target_id", "person_id"],
                                               name="engagement_rating_once")]
        indexes = [models.Index(fields=["target_type", "target_id", "id"], name="engagement_rating_target"),
                   models.Index(fields=["person_id", "id"], name="engagement_rating_person")]


class Bookmark(_Engagement):
    collection = models.CharField(max_length=60, blank=True, default="")

    class Meta:
        db_table = "engagement_bookmark"
        constraints = [models.UniqueConstraint(fields=["target_type", "target_id", "person_id"],
                                               name="engagement_bookmark_once")]
        indexes = [models.Index(fields=["person_id", "collection", "id"], name="engagement_bookmark_person")]


class Follow(_Engagement):
    class Meta:
        db_table = "engagement_follow"
        constraints = [models.UniqueConstraint(fields=["target_type", "target_id", "person_id"],
                                               name="engagement_follow_once")]
        indexes = [models.Index(fields=["target_type", "target_id"], name="engagement_follow_target"),
                   models.Index(fields=["person_id", "id"], name="engagement_follow_person")]


class Share(_Engagement):
    destination_type = models.CharField(max_length=64, blank=True, default="")
    destination_id = models.CharField(max_length=128, blank=True, default="")
    note = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        db_table = "engagement_share"
        indexes = [models.Index(fields=["target_type", "target_id"], name="engagement_share_target"),
                   models.Index(fields=["person_id", "id"], name="engagement_share_person")]


class Mention(_Engagement):
    mentioned_id = models.UUIDField()

    class Meta:
        db_table = "engagement_mention"
        constraints = [models.UniqueConstraint(fields=["target_type", "target_id", "mentioned_id"],
                                               name="engagement_mention_once")]
        indexes = [models.Index(fields=["mentioned_id", "id"], name="engagement_mention_person")]


class Report(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    target_type = models.CharField(max_length=64)
    target_id = models.CharField(max_length=128)
    reporter_id = models.UUIDField()
    reason = models.CharField(max_length=20)
    details = models.TextField(blank=True, default="")
    status = models.CharField(max_length=15, default="open")
    decided_by = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True)
    note = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "engagement_report"
        indexes = [models.Index(fields=["target_type", "target_id", "status"], name="engagement_report_target"),
                   models.Index(fields=["status", "id"], name="engagement_report_status"),
                   models.Index(fields=["reporter_id", "id"], name="engagement_report_reporter")]


class Counter(models.Model):
    id = models.BigAutoField(primary_key=True)
    target_type = models.CharField(max_length=64)
    target_id = models.CharField(max_length=128)
    container_id = models.UUIDField()
    reactions = models.JSONField(default=dict, blank=True)
    reactions_total = models.PositiveIntegerField(default=0)
    ratings = models.JSONField(default=dict, blank=True)
    ratings_count = models.PositiveIntegerField(default=0)
    ratings_sum = models.PositiveBigIntegerField(default=0)
    bookmarks = models.PositiveIntegerField(default=0)
    follows = models.PositiveIntegerField(default=0)
    shares = models.PositiveIntegerField(default=0)
    reports_open = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "engagement_counter"
        constraints = [models.UniqueConstraint(fields=["target_type", "target_id"], name="engagement_counter_once")]
        indexes = [models.Index(fields=["target_type", "container_id"], name="engagement_counter_place")]


class StickerPack(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=100)
    status = models.CharField(max_length=10, default="active")
    position = models.PositiveIntegerField(default=0)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "engagement_sticker_pack"
        constraints = [models.UniqueConstraint(fields=["container_id", "code"], name="engagement_pack_code")]


class Sticker(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    pack_id = models.UUIDField()
    container_id = models.UUIDField()
    name = models.CharField(max_length=60)
    file_id = models.UUIDField()
    emoji = models.CharField(max_length=32, blank=True, default="")
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "engagement_sticker"
        indexes = [models.Index(fields=["pack_id", "position"], name="engagement_sticker_order")]
