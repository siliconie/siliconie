from django.db import models

from siliconie.kernel.ids import new_id


class Client(models.Model):
    container_id = models.UUIDField()
    account_id = models.UUIDField()
    name = models.CharField(max_length=100)
    permissions = models.JSONField(default=list)
    added_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    test = models.BooleanField(default=False)

    class Meta:
        db_table = "gateway_client"
        constraints = [models.UniqueConstraint(fields=["container_id", "account_id"], name="gateway_client_account")]


class Transaction(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    client_id = models.UUIDField()
    kind = models.CharField(max_length=10)
    reference = models.CharField(max_length=100)
    payment_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    test = models.BooleanField(default=False)

    class Meta:
        db_table = "gateway_transaction"
        constraints = [models.UniqueConstraint(fields=["container_id", "client_id", "reference"],
                                               name="gateway_transaction_reference")]
        indexes = [models.Index(fields=["container_id", "-id"], name="gateway_transaction_place"),
                   models.Index(fields=["payment_id"], name="gateway_transaction_payment")]


class Delivery(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    transaction_id = models.UUIDField()
    event = models.CharField(max_length=40)
    status = models.CharField(max_length=10)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_status = models.PositiveSmallIntegerField(null=True, blank=True)
    last_error = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    next_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "gateway_delivery"
        indexes = [models.Index(fields=["container_id", "-id"], name="gateway_delivery_place")]
