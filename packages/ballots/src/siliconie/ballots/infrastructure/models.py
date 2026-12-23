import uuid

from django.db import models

from siliconie.kernel import new_id


class Ballot(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    kind = models.CharField(max_length=10)
    choice = models.CharField(max_length=5)
    most = models.PositiveSmallIntegerField(default=1)
    seats = models.PositiveSmallIntegerField(default=1)
    secret = models.BooleanField(default=True)
    live = models.BooleanField(default=False)
    voters = models.CharField(max_length=10)
    quorum = models.PositiveSmallIntegerField(default=0)
    opens_at = models.DateTimeField(null=True, blank=True)
    closes_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, db_index=True)
    eligible = models.PositiveIntegerField(default=0)
    result = models.JSONField(default=dict, blank=True)
    reason = models.CharField(max_length=500, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    opened_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ballots_ballot"


class Option(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    ballot = models.ForeignKey(Ballot, on_delete=models.CASCADE, related_name="+")
    label = models.CharField(max_length=200)
    position = models.PositiveSmallIntegerField(default=0)
    person_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "ballots_option"


class Elector(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    ballot = models.ForeignKey(Ballot, on_delete=models.CASCADE, related_name="+")
    person_id = models.UUIDField(db_index=True)
    listed = models.BooleanField(default=False)
    voted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ballots_elector"
        constraints = [models.UniqueConstraint(fields=["ballot", "person_id"], name="ballots_one_elector")]


class Choice(models.Model):
    """No time is kept, and ids are random rather than ordered by time: in a secret ballot either could tell whose a
    choice was, next to when each person voted."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ballot = models.ForeignKey(Ballot, on_delete=models.CASCADE, related_name="+")
    option = models.ForeignKey(Option, on_delete=models.CASCADE, related_name="+")
    person_id = models.UUIDField(null=True, blank=True, db_index=True)

    class Meta:
        db_table = "ballots_choice"
