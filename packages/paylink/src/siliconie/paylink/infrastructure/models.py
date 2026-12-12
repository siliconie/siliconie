from django.db import models

from siliconie.kernel.ids import new_id


class Link(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    slug = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    currency = models.CharField(max_length=3)
    amount_type = models.CharField(max_length=10, default="fixed")
    amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    min_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    max_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    active = models.BooleanField(default=True)
    max_uses = models.PositiveIntegerField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    use_count = models.PositiveIntegerField(default=0)
    collected = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    sign_in = models.BooleanField(default=False)
    form_id = models.UUIDField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "paylink_link"
        indexes = [models.Index(fields=["container_id", "-id"], name="paylink_link_place")]


class LinkPayment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    link_id = models.UUIDField()
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=10, default="pending")
    payment_id = models.UUIDField(null=True, blank=True)
    payer_name = models.CharField(max_length=100, blank=True, default="")
    payer_id = models.UUIDField(null=True, blank=True)
    response_id = models.UUIDField(null=True, blank=True, unique=True)  # an answer pays once
    detail = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "paylink_payment"
        indexes = [models.Index(fields=["container_id", "-id"], name="paylink_payment_place"),
                   models.Index(fields=["link_id", "-id"], name="paylink_payment_link")]


class Request(models.Model):
    """A Pay For Me request: a goal others pay towards."""

    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    link_id = models.UUIDField(null=True, blank=True)
    answer_id = models.UUIDField(null=True, blank=True)
    purpose = models.CharField(max_length=60, blank=True, default="")
    reference = models.CharField(max_length=100, blank=True, default="")
    slug = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=120)
    currency = models.CharField(max_length=3)
    target = models.DecimalField(max_digits=18, decimal_places=2)
    requester = models.UUIDField()
    state = models.CharField(max_length=10, default="open")
    collected = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    contributors = models.PositiveIntegerField(default=0)
    message = models.CharField(max_length=500, blank=True, default="")
    show_contributors = models.BooleanField(default=True)
    limits = models.JSONField(default=dict, blank=True)
    parent_id = models.UUIDField(null=True, blank=True)
    depth = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=30, blank=True, default="")
    funded_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "paylink_request"
        indexes = [models.Index(fields=["container_id", "-id"], name="paylink_request_place"),
                   models.Index(fields=["requester", "-id"], name="paylink_request_person"),
                   models.Index(fields=["parent_id"], name="paylink_request_parent")]


class Contribution(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    request_id = models.UUIDField()
    container_id = models.UUIDField()
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=15, default="pending")
    payment_id = models.UUIDField(null=True, blank=True)
    held = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    person = models.UUIDField(null=True, blank=True)
    name = models.CharField(max_length=100, blank=True, default="")
    message = models.CharField(max_length=500, blank=True, default="")
    anonymous = models.BooleanField(default=False)
    late = models.BooleanField(default=False)
    share_id = models.UUIDField(null=True, blank=True)
    reserved_until = models.DateTimeField(null=True, blank=True)
    detail = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "paylink_contribution"
        indexes = [models.Index(fields=["request_id", "id"], name="paylink_contribution_request")]
