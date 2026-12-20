from django.db import models

from siliconie.kernel import new_id


class Offer(models.Model):
    repository_id = models.UUIDField(primary_key=True)
    container_id = models.UUIDField()
    who = models.CharField(max_length=10)
    licence = models.CharField(max_length=20)
    note = models.TextField(blank=True, default="")
    attribution = models.CharField(max_length=500, blank=True, default="")
    returns = models.BooleanField(default=True)
    updated_by = models.UUIDField(null=True, blank=True, db_index=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "forks_offer"


class Fork(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    container_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=100)
    origin_id = models.UUIDField(db_index=True)
    origin_place = models.UUIDField()
    branch_id = models.UUIDField()
    credits = models.JSONField(default=list)
    created_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "forks_fork"


class Import(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    fork_id = models.UUIDField(db_index=True)
    theirs = models.UUIDField()
    number = models.PositiveIntegerField()
    ours = models.UUIDField()
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "forks_import"


class Twin(models.Model):
    """One item or file, there and here."""

    fork_id = models.UUIDField()
    what = models.CharField(max_length=4)
    theirs = models.UUIDField()
    ours = models.UUIDField()

    class Meta:
        db_table = "forks_twin"
        constraints = [
            models.UniqueConstraint(fields=["fork_id", "what", "theirs"], name="forks_twin_theirs"),
            models.UniqueConstraint(fields=["fork_id", "what", "ours"], name="forks_twin_ours")]


class Sent(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    fork_id = models.UUIDField(db_index=True)
    proposal_id = models.UUIDField()
    ours = models.UUIDField()
    theirs = models.UUIDField(null=True, blank=True)
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "forks_sent"
