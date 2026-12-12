from django.db import models

from siliconie.kernel.ids import new_id


class Thread(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    kind = models.CharField(max_length=10)
    title = models.CharField(max_length=100, blank=True, default="")
    description = models.TextField(blank=True, default="")
    subject_type = models.CharField(max_length=64, blank=True, default="")
    subject_id = models.CharField(max_length=128, blank=True, default="")
    direct_key = models.CharField(max_length=80, blank=True, default="")
    broadcast = models.BooleanField(default=False)
    status = models.CharField(max_length=10, default="active")
    created_by = models.UUIDField(null=True, blank=True)
    last_seq = models.PositiveBigIntegerField(default=0)
    last_message_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "thread_thread"
        constraints = [
            models.UniqueConstraint(fields=["container_id", "direct_key"], condition=~models.Q(direct_key=""),
                                    name="thread_direct_once"),
            models.UniqueConstraint(fields=["subject_type", "subject_id"], condition=~models.Q(subject_type=""),
                                    name="thread_subject_once"),
        ]


class Participant(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    thread_id = models.UUIDField()
    container_id = models.UUIDField()
    person_id = models.UUIDField()
    role = models.CharField(max_length=10, default="member")
    status = models.CharField(max_length=10, default="active")
    last_read_seq = models.PositiveBigIntegerField(default=0)
    muted = models.BooleanField(default=False)
    notify = models.CharField(max_length=10, default="all")
    joined_at = models.DateTimeField(null=True)
    left_at = models.DateTimeField(null=True)
    hidden_before = models.PositiveBigIntegerField(default=0)

    class Meta:
        db_table = "thread_participant"
        constraints = [models.UniqueConstraint(fields=["thread_id", "person_id"], name="thread_participant_once")]
        indexes = [models.Index(fields=["person_id", "status"], name="thread_participant_person")]


class Message(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    thread_id = models.UUIDField()
    container_id = models.UUIDField()
    seq = models.PositiveBigIntegerField()
    kind = models.CharField(max_length=10)
    sender_id = models.UUIDField(null=True, blank=True)
    body = models.TextField(blank=True, default="")
    reply_to = models.UUIDField(null=True, blank=True)
    forwarded_from = models.UUIDField(null=True, blank=True)
    sticker_id = models.UUIDField(null=True, blank=True)
    data = models.JSONField(default=dict, blank=True)
    mentions = models.JSONField(default=list, blank=True)
    client_id = models.CharField(max_length=64, blank=True, default="")
    edited_at = models.DateTimeField(null=True)
    deleted_at = models.DateTimeField(null=True)
    deleted_by = models.UUIDField(null=True, blank=True)
    pinned_at = models.DateTimeField(null=True)
    pinned_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "thread_message"
        constraints = [
            models.UniqueConstraint(fields=["thread_id", "seq"], name="thread_message_seq"),
            models.UniqueConstraint(fields=["thread_id", "sender_id", "client_id"], condition=~models.Q(client_id=""),
                                    name="thread_message_client_id"),
        ]
        indexes = [models.Index(fields=["sender_id", "id"], name="thread_message_sender")]


class Attachment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    message_id = models.UUIDField()
    thread_id = models.UUIDField()
    container_id = models.UUIDField()
    file_id = models.UUIDField()
    kind = models.CharField(max_length=10)
    name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=127)
    size = models.PositiveBigIntegerField()
    duration_ms = models.PositiveIntegerField(null=True)
    width = models.PositiveIntegerField(null=True)
    height = models.PositiveIntegerField(null=True)
    waveform = models.JSONField(default=list, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "thread_attachment"
        indexes = [models.Index(fields=["message_id"], name="thread_attachment_message"),
                   models.Index(fields=["file_id"], name="thread_attachment_file")]
