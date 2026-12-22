from django.db import models


def money(**extra):
    return models.DecimalField(max_digits=18, decimal_places=2, **extra)


class Wallet(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    person_id = models.UUIDField()
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=10)
    frozen_reason = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "wallet_wallet"
        constraints = [models.UniqueConstraint(fields=["person_id", "currency"], name="wallet_one_per_currency")]


class Movement(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name="movements", db_index=False)
    kind = models.CharField(max_length=10)
    amount = money()
    balance = money()
    payment_id = models.UUIDField(unique=True)  # a payment moves a wallet once
    place_id = models.UUIDField(null=True, blank=True)
    description = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    other_person_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "wallet_movement"
        indexes = [models.Index(fields=["wallet", "id"], name="wallet_movement_wallet")]


class TopUp(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name="topups", db_index=False)
    amount = money()
    status = models.CharField(max_length=10)
    payment_id = models.UUIDField(null=True, blank=True)
    credited = money(default=0)
    failure = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "wallet_topup"
        indexes = [models.Index(fields=["wallet", "status"], name="wallet_topup_waiting")]


class Withdrawal(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name="withdrawals", db_index=False)
    amount = money()
    phone = models.CharField(max_length=32)
    network = models.CharField(max_length=30, blank=True, default="")
    status = models.CharField(max_length=10)
    payment_id = models.UUIDField(null=True, blank=True)
    received = money(default=0)
    failure = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "wallet_withdrawal"
        indexes = [models.Index(fields=["wallet", "id"], name="wallet_withdrawal_wallet")]
