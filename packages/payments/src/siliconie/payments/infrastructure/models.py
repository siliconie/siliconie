from django.db import models

from siliconie.kernel.ids import new_id


class Payment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    kind = models.CharField(max_length=10)
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    currency = models.CharField(max_length=3)
    method = models.CharField(max_length=20)
    account = models.CharField(max_length=40)
    network = models.CharField(max_length=30, blank=True, default="")
    account_name = models.CharField(max_length=100, blank=True, default="")
    provider = models.CharField(max_length=60)
    provider_ref = models.CharField(max_length=100, blank=True, default="")
    status = models.CharField(max_length=10)
    purpose = models.CharField(max_length=100, blank=True, default="")
    reference = models.CharField(max_length=100, blank=True, default="")
    description = models.CharField(max_length=200, blank=True, default="")
    refund_of = models.UUIDField(null=True, blank=True)
    refunded = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    fee = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    person = models.UUIDField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True)
    detail = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    settled_at = models.DateTimeField(null=True, blank=True)
    check_until = models.DateTimeField(null=True, blank=True)
    next_url = models.CharField(max_length=500, blank=True, default="")
    test = models.BooleanField(default=False)

    class Meta:
        db_table = "payments_payment"
        indexes = [
            models.Index(fields=["container_id", "-id"], name="payments_place"),
            models.Index(fields=["provider", "provider_ref"], name="payments_provider_ref"),
            models.Index(fields=["refund_of"], name="payments_refund_of"),
            models.Index(fields=["container_id", "purpose", "reference"], name="payments_purpose"),
            models.Index(fields=["person"], name="payments_person"),
            models.Index(fields=["status", "created_at"], name="payments_status_made"),
        ]


class Account(models.Model):
    """A ledger account. Its balance is kept with it, and always equals the sum of its lines."""

    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    key = models.CharField(max_length=120, unique=True)
    kind = models.CharField(max_length=12)
    currency = models.CharField(max_length=3)
    container_id = models.UUIDField()
    provider = models.CharField(max_length=60, blank=True, default="")
    balance = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    status = models.CharField(max_length=10, default="active")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "payments_account"
        indexes = [models.Index(fields=["container_id", "kind"], name="payments_account_place")]


class Posting(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    key = models.CharField(max_length=160, unique=True)
    kind = models.CharField(max_length=12)
    currency = models.CharField(max_length=3)
    container_id = models.UUIDField(null=True, blank=True)
    payment_id = models.UUIDField(null=True, blank=True)
    reverses = models.UUIDField(null=True, blank=True)
    reversed_by = models.UUIDField(null=True, blank=True)
    reference = models.CharField(max_length=100, blank=True, default="")
    memo = models.CharField(max_length=200, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "payments_posting"
        indexes = [models.Index(fields=["container_id", "-id"], name="payments_posting_place"),
                   models.Index(fields=["payment_id"], name="payments_posting_payment")]


class Line(models.Model):
    id = models.BigAutoField(primary_key=True)
    posting = models.ForeignKey(Posting, on_delete=models.PROTECT, related_name="lines")
    account_id = models.UUIDField()
    amount = models.DecimalField(max_digits=18, decimal_places=2)
    balance_after = models.DecimalField(max_digits=18, decimal_places=2)

    class Meta:
        db_table = "payments_line"
        indexes = [models.Index(fields=["account_id", "-id"], name="payments_line_account")]


class Custody(models.Model):
    """A place whose money the platform holds."""

    container_id = models.UUIDField(primary_key=True)
    since = models.DateTimeField(null=True)
    by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "payments_custody"


class FeeRule(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    direction = models.CharField(max_length=10)
    provider = models.CharField(max_length=60, blank=True, default="")
    method = models.CharField(max_length=20, blank=True, default="")
    currency = models.CharField(max_length=3, blank=True, default="")
    container_id = models.UUIDField(null=True, blank=True)
    percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    flat = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    least = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    most = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    updated_by = models.UUIDField(null=True, blank=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "payments_fee_rule"
        constraints = [models.UniqueConstraint(fields=["direction", "provider", "method", "currency", "container_id"],
                                               nulls_distinct=False, name="payments_fee_rule_one")]


class SavedMethod(models.Model):
    """A way a person chose to keep for paying next time: a mobile money number, or a card the provider keeps
    (``token`` is the provider's own handle to it; the platform never sees the card number)."""

    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    person_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=20)  # mobile_money or card
    account = models.CharField(max_length=120)  # the number, or for a card the payer's email or phone
    network = models.CharField(max_length=40, blank=True, default="")
    provider = models.CharField(max_length=60, blank=True, default="")
    token = models.CharField(max_length=255, blank=True, default="")
    label = models.CharField(max_length=80, blank=True, default="")  # such as "Visa ending 4242"
    preferred = models.BooleanField(default=False)
    created_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "payments_saved_method"
        constraints = [models.UniqueConstraint(fields=["person_id", "kind", "account"],
                                               name="payments_saved_method_one")]
