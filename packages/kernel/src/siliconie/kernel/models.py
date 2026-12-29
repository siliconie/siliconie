"""The kernel's own tables: settings values, the audit log, the event outbox and idempotency records."""
from __future__ import annotations

from django.db import models

from .ids import new_id


class SettingValue(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    key = models.CharField(max_length=200)
    value = models.JSONField(null=True)
    locked = models.BooleanField(default=False)
    updated_by = models.UUIDField(null=True)
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "siliconie_setting"
        constraints = [models.UniqueConstraint(fields=["container_id", "key"], name="siliconie_setting_once")]
        indexes = [models.Index(fields=["key", "container_id"], name="siliconie_setting_key")]


class ActorSettingValue(models.Model):
    """An actor's own value of a personal setting: for one container (and those below it), or for the whole
    platform when ``container_id`` is the root's."""

    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    actor_id = models.UUIDField()
    container_id = models.UUIDField()
    key = models.CharField(max_length=200)
    value = models.JSONField(null=True)
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "siliconie_actor_setting"
        constraints = [models.UniqueConstraint(fields=["actor_id", "container_id", "key"],
                                               name="siliconie_actor_setting_once")]
        indexes = [models.Index(fields=["actor_id", "key"], name="siliconie_actor_setting_key")]


class AuditChain(models.Model):
    """The head of one hash chain: one chain per isolation boundary."""

    key = models.UUIDField(primary_key=True)
    head = models.CharField(max_length=64, default="")
    length = models.BigIntegerField(default=0)

    class Meta:
        db_table = "siliconie_audit_chain"


class AuditRecord(models.Model):
    """One audit entry. Append-only: the database refuses updates and deletes (see migration 0002)."""

    id = models.UUIDField(primary_key=True, editable=False)
    chain = models.UUIDField()
    seq = models.BigIntegerField()
    at = models.DateTimeField()
    operation = models.CharField(max_length=200)
    outcome = models.CharField(max_length=10)
    code = models.CharField(max_length=100, blank=True)
    request_id = models.UUIDField()
    channel = models.CharField(max_length=30)
    audience = models.CharField(max_length=30, blank=True, default="")
    actor_id = models.UUIDField(null=True)
    actor_kind = models.CharField(max_length=20, blank=True)
    container_id = models.UUIDField(null=True)
    resource_type = models.CharField(max_length=200, blank=True)
    resource_id = models.CharField(max_length=200, blank=True)
    decided_by = models.CharField(max_length=100, blank=True)
    changed = models.JSONField(default=list)
    prev_hash = models.CharField(max_length=64)
    hash = models.CharField(max_length=64)

    class Meta:
        db_table = "siliconie_audit"
        constraints = [models.UniqueConstraint(fields=["chain", "seq"], name="siliconie_audit_seq")]
        indexes = [models.Index(fields=["container_id", "at"], name="siliconie_audit_container")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("audit entries cannot be changed")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("audit entries cannot be deleted")


class OutboxEvent(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    name = models.CharField(max_length=200)
    version = models.PositiveIntegerField()
    container_id = models.UUIDField()
    actor_id = models.UUIDField(null=True)
    actor_kind = models.CharField(max_length=20)
    request_id = models.UUIDField(null=True)
    payload = models.JSONField()
    created_at = models.DateTimeField()
    completed_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "siliconie_outbox"
        indexes = [models.Index(fields=["completed_at", "id"], name="siliconie_outbox_pending")]


class ListenerDelivery(models.Model):
    """One listener's progress on one event, so a listener that succeeded is not run again."""

    event = models.ForeignKey(OutboxEvent, on_delete=models.CASCADE, related_name="deliveries")
    listener = models.CharField(max_length=300)
    attempts = models.PositiveIntegerField(default=0)
    delivered_at = models.DateTimeField(null=True)
    last_error = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "siliconie_outbox_delivery"
        constraints = [models.UniqueConstraint(fields=["event", "listener"], name="siliconie_delivery_once")]


class IdempotencyRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    actor_id = models.UUIDField(null=True)
    container_id = models.UUIDField()
    key = models.CharField(max_length=200)
    operation = models.CharField(max_length=200)
    fingerprint = models.CharField(max_length=64)
    response = models.JSONField(null=True)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "siliconie_idempotency"
        constraints = [models.UniqueConstraint(fields=["actor_id", "container_id", "key"],
                                               name="siliconie_idempotency_once", nulls_distinct=False)]


class SecretValue(models.Model):
    """A secret, sealed with the master key and bound to its container and name."""

    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    name = models.CharField(max_length=200)
    sealed = models.TextField()
    updated_by = models.UUIDField(null=True)
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "siliconie_secret"
        constraints = [models.UniqueConstraint(fields=["container_id", "name"], name="siliconie_secret_once")]
        indexes = [models.Index(fields=["name", "container_id"], name="siliconie_secret_name")]


class SigningKey(models.Model):
    kid = models.CharField(max_length=64, primary_key=True)
    purpose = models.CharField(max_length=100)
    sealed = models.TextField()
    created_at = models.DateTimeField()
    retired_at = models.DateTimeField(null=True)  # no longer signs
    expires_at = models.DateTimeField(null=True)  # no longer verifies

    class Meta:
        db_table = "siliconie_signing_key"
        constraints = [models.UniqueConstraint(fields=["purpose"], condition=models.Q(retired_at__isnull=True),
                                               name="siliconie_signing_key_current")]


class Job(models.Model):
    """An operation to run later. Its input is stored as written, so it must never hold a secret or a code."""

    id = models.UUIDField(primary_key=True, editable=False)
    operation = models.CharField(max_length=200)
    input = models.JSONField(default=dict)
    container_id = models.UUIDField()
    run_at = models.DateTimeField()
    status = models.CharField(max_length=10, default="queued")  # queued, running, done, dead, cancelled
    attempts = models.PositiveIntegerField(default=0)
    max_attempts = models.PositiveIntegerField(default=5)
    every_seconds = models.PositiveIntegerField(null=True)
    key = models.CharField(max_length=200, null=True)
    last_error = models.CharField(max_length=200, blank=True)
    result = models.JSONField(null=True)
    created_at = models.DateTimeField()
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "siliconie_job"
        indexes = [models.Index(fields=["status", "run_at"], name="siliconie_job_due")]
        constraints = [models.UniqueConstraint(fields=["key"], condition=models.Q(status="queued"),
                                               name="siliconie_job_key_waiting")]
