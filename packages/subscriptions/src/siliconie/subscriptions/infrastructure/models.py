from django.db import models

from siliconie.kernel.ids import new_id

MONEY = {"max_digits": 18, "decimal_places": 2}


class Category(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=500, blank=True, default="")
    position = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, default="active")
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "subscriptions_category"
        constraints = [models.UniqueConstraint(fields=["container_id", "code"], name="subscriptions_category_code")]


class Plan(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=100)
    price = models.DecimalField(**MONEY)
    currency = models.CharField(max_length=3)
    interval = models.CharField(max_length=5, default="month")
    every = models.PositiveSmallIntegerField(default=1)
    trial_days = models.PositiveSmallIntegerField(default=0)
    description = models.TextField(blank=True, default="")
    features = models.JSONField(default=list, blank=True)
    benefits = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, default="active")
    category_id = models.UUIDField(null=True, blank=True)
    labels = models.JSONField(default=list, blank=True)
    badge = models.CharField(max_length=40, blank=True, default="")
    kind = models.CharField(max_length=40, blank=True, default="")
    position = models.PositiveIntegerField(default=0)
    visibility = models.CharField(max_length=10, default="members")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "subscriptions_plan"
        constraints = [models.UniqueConstraint(fields=["container_id", "code"], name="subscriptions_plan_code")]
        indexes = [models.Index(fields=["visibility", "status"], name="subscriptions_plan_public")]


class Parameter(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    plan_id = models.UUIDField()
    key = models.CharField(max_length=64)
    name = models.CharField(max_length=100)
    value_type = models.CharField(max_length=10, default="number")
    limit = models.JSONField(null=True, blank=True)
    unit = models.CharField(max_length=30, blank=True, default="")
    description = models.CharField(max_length=300, blank=True, default="")
    enforcement = models.CharField(max_length=4, default="hard")
    reset = models.CharField(max_length=6, default="never")
    position = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "subscriptions_parameter"
        constraints = [models.UniqueConstraint(fields=["plan_id", "key"], name="subscriptions_parameter_key")]


class Subscription(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    plan_id = models.UUIDField()
    subscriber = models.UUIDField()
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=10, default="trialing")
    source = models.CharField(max_length=12, default="checkout")
    period_start = models.DateTimeField(null=True, blank=True)
    period_end = models.DateTimeField(null=True, blank=True)
    next_billing_at = models.DateTimeField(null=True, blank=True)
    failed_count = models.PositiveSmallIntegerField(default=0)
    cancel_at_period_end = models.BooleanField(default=False)
    canceled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=20, blank=True, default="")
    pay_phone = models.CharField(max_length=100, blank=True, default="")
    pay_network = models.CharField(max_length=30, blank=True, default="")
    ends_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "subscriptions_subscription"
        indexes = [models.Index(fields=["container_id", "-id"], name="subscriptions_sub_place"),
                   models.Index(fields=["subscriber", "-id"], name="subscriptions_sub_person"),
                   models.Index(fields=["plan_id", "status"], name="subscriptions_sub_plan")]


class Usage(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    subscription_id = models.UUIDField()
    key = models.CharField(max_length=64)
    name = models.CharField(max_length=100)
    value_type = models.CharField(max_length=10, default="number")
    limit = models.JSONField(null=True, blank=True)
    unit = models.CharField(max_length=30, blank=True, default="")
    enforcement = models.CharField(max_length=4, default="hard")
    reset = models.CharField(max_length=6, default="never")
    used = models.PositiveBigIntegerField(default=0)
    period_start = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "subscriptions_usage"
        constraints = [models.UniqueConstraint(fields=["subscription_id", "key"], name="subscriptions_usage_key")]


class Balance(models.Model):
    """A person's credit with a place in one currency: the sum of their entries there."""

    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    person = models.UUIDField()
    currency = models.CharField(max_length=3)
    balance = models.DecimalField(**MONEY, default=0)

    class Meta:
        db_table = "subscriptions_balance"
        constraints = [models.UniqueConstraint(fields=["container_id", "person", "currency"],
                                               name="subscriptions_balance_one")]
        indexes = [models.Index(fields=["person"], name="subscriptions_balance_person")]


class Entry(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    person = models.UUIDField()
    currency = models.CharField(max_length=3)
    amount = models.DecimalField(**MONEY)
    kind = models.CharField(max_length=12)
    reference = models.CharField(max_length=120)
    subscription_id = models.UUIDField(null=True, blank=True)
    plan_id = models.UUIDField(null=True, blank=True)
    period_start = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "subscriptions_entry"
        constraints = [models.UniqueConstraint(fields=["container_id", "reference"], name="subscriptions_entry_once")]
        indexes = [models.Index(fields=["container_id", "kind", "created_at"], name="subscriptions_entry_place"),
                   models.Index(fields=["person", "-id"], name="subscriptions_entry_person"),
                   models.Index(fields=["subscription_id"], name="subscriptions_entry_sub")]


class Checkout(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    kind = models.CharField(max_length=10)
    person = models.UUIDField()
    amount = models.DecimalField(**MONEY)
    currency = models.CharField(max_length=3)
    plan_id = models.UUIDField(null=True, blank=True)
    subscription_id = models.UUIDField(null=True, blank=True)
    payment_id = models.UUIDField(null=True, blank=True)
    state = models.CharField(max_length=8, default="waiting")
    detail = models.CharField(max_length=200, blank=True, default="")
    phone = models.CharField(max_length=100, blank=True, default="")
    network = models.CharField(max_length=30, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "subscriptions_checkout"
        indexes = [models.Index(fields=["subscription_id", "state"], name="subscriptions_checkout_sub")]


class Action(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    subscription_id = models.UUIDField()
    actor = models.UUIDField(null=True, blank=True)
    action = models.CharField(max_length=30)
    detail = models.JSONField(default=dict, blank=True)
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "subscriptions_action"
        indexes = [models.Index(fields=["subscription_id", "-id"], name="subscriptions_action_sub")]


class Code(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    code = models.CharField(max_length=40, unique=True)
    plan_id = models.UUIDField()
    ends_on = models.DateField()
    starts_on = models.DateField(null=True, blank=True)
    max_uses = models.PositiveIntegerField(null=True, blank=True)
    uses = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)
    note = models.CharField(max_length=200, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "subscriptions_code"
        indexes = [models.Index(fields=["container_id", "-id"], name="subscriptions_code_place")]


class Redemption(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    code_id = models.UUIDField()
    container_id = models.UUIDField()
    person = models.UUIDField()
    subscription_id = models.UUIDField()
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "subscriptions_redemption"
        constraints = [models.UniqueConstraint(fields=["code_id", "person"], name="subscriptions_redemption_once")]
