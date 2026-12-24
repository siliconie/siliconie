from django.db import models

from siliconie.kernel import new_id


class Campaign(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=200)
    story = models.TextField(blank=True, default="")
    goal = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="TZS")
    ends_at = models.DateTimeField(null=True, blank=True)
    visibility = models.CharField(max_length=10)
    status = models.CharField(max_length=10, db_index=True)
    minimum = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    suggested = models.JSONField(default=list, blank=True)
    show_amounts = models.BooleanField(default=False)
    raised = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    givers = models.PositiveIntegerField(default=0)
    reason = models.CharField(max_length=500, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    launched_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    goal_reached_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "fundraising_campaign"


class Gift(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="+")
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    currency = models.CharField(max_length=3)
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    name = models.CharField(max_length=100, blank=True, default="")
    public = models.BooleanField(default=False)
    message = models.CharField(max_length=500, blank=True, default="")
    way = models.CharField(max_length=10)
    reference = models.CharField(max_length=100, blank=True, default="")
    status = models.CharField(max_length=10, db_index=True)
    payment_id = models.UUIDField(null=True, blank=True)
    recorded_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    received_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "fundraising_gift"


class Update(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="+")
    title = models.CharField(max_length=200)
    body = models.TextField()
    by = models.UUIDField(null=True, blank=True)
    at = models.DateTimeField()

    class Meta:
        db_table = "fundraising_update"


class Milestone(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="+")
    title = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    position = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=10)
    note = models.CharField(max_length=2000, blank=True, default="")
    spent_at = models.DateTimeField(null=True, blank=True)
    spent_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "fundraising_milestone"
