from django.db import models

from siliconie.kernel import new_id

from ..domain.entities import LIVE


class Proposal(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    repository_id = models.UUIDField()
    container_id = models.UUIDField()
    kind = models.CharField(max_length=100)
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    status = models.CharField(max_length=10)
    source_id = models.UUIDField()
    target_id = models.UUIDField()
    made_branch = models.BooleanField(default=False)
    sent_head = models.UUIDField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True)
    author_id = models.UUIDField(null=True, blank=True, db_index=True)
    note = models.TextField(blank=True, default="")
    decided_by = models.UUIDField(null=True, blank=True, db_index=True)
    decided_at = models.DateTimeField(null=True)
    replaced_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "proposals_proposal"
        indexes = [models.Index(fields=["container_id", "status"], name="proposals_by_place")]
        constraints = [
            models.UniqueConstraint(fields=["repository_id", "number"], name="proposals_number"),
            models.UniqueConstraint(fields=["source_id"], condition=models.Q(status__in=LIVE),
                                    name="proposals_one_live")]


class Count(models.Model):
    """The last number given in a repository."""

    repository_id = models.UUIDField(primary_key=True)
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "proposals_count"


class Review(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    proposal_id = models.UUIDField(db_index=True)
    verdict = models.CharField(max_length=10)
    head_id = models.UUIDField()
    note = models.TextField(blank=True, default="")
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "proposals_review"


class Acceptance(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    proposal_id = models.UUIDField(db_index=True)
    repository_id = models.UUIDField(db_index=True)
    revision_id = models.UUIDField()
    whole = models.BooleanField()
    note = models.TextField(blank=True, default="")
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "proposals_acceptance"


class Credit(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    repository_id = models.UUIDField()
    proposal_id = models.UUIDField()
    revision_id = models.UUIDField()
    role = models.CharField(max_length=10)
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "proposals_credit"
        indexes = [models.Index(fields=["repository_id", "revision_id"], name="proposals_credit_of")]
