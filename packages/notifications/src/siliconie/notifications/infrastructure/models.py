from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q

from siliconie.kernel.ids import new_id


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    recipient_id = models.UUIDField()
    container_id = models.UUIDField(db_index=True)
    type = models.CharField(max_length=100)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, default="")
    link = models.CharField(max_length=500, blank=True, default="")
    app = models.CharField(max_length=60, blank=True, default="")
    channels = ArrayField(models.CharField(max_length=20), default=list, blank=True)
    sender_id = models.UUIDField(null=True, blank=True)
    scheduled_for = models.DateTimeField(null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    delivery = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "notifications_notification"
        indexes = [
            models.Index(fields=["recipient_id", "-id"], name="notifications_inbox"),
            models.Index(fields=["recipient_id", "released_at"], name="notifications_released"),
            models.Index(fields=["recipient_id"], condition=Q(read_at__isnull=True, released_at__isnull=False),
                         name="notifications_unread"),
        ]


class Device(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    person_id = models.UUIDField(db_index=True)
    token = models.CharField(max_length=4096, unique=True)
    platform = models.CharField(max_length=10)
    app = models.CharField(max_length=60, blank=True, default="")
    device_id = models.CharField(max_length=200, blank=True, default="")
    name = models.CharField(max_length=120, blank=True, default="")
    last_seen_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "notifications_device"


class Preference(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    person_id = models.UUIDField(db_index=True)
    channel = models.CharField(max_length=20)
    type_prefix = models.CharField(max_length=100)
    enabled = models.BooleanField()
    changed_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "notifications_preference"
        constraints = [models.UniqueConstraint(fields=["person_id", "channel", "type_prefix"],
                                               name="notifications_one_preference")]


class Dispatch(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="dispatches")
    channel = models.CharField(max_length=20)
    provider = models.CharField(max_length=60)
    provider_id = models.CharField(max_length=200, blank=True, default="")
    status = models.CharField(max_length=10)
    detail = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    changed_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "notifications_dispatch"
        indexes = [models.Index(fields=["provider", "provider_id"], name="notifications_receipt")]
