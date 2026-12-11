from django.db import models

from siliconie.kernel.ids import new_id


class Book(models.Model):
    container_id = models.UUIDField(primary_key=True)
    currency = models.CharField(max_length=3)
    next_number = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "finance_book"


class Account(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=100)
    type = models.CharField(max_length=10)
    role = models.CharField(max_length=20, blank=True, default="")
    active = models.BooleanField(default=True)
    description = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "finance_account"
        constraints = [models.UniqueConstraint(fields=["container_id", "code"], name="finance_account_code")]


class Entry(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    number = models.PositiveIntegerField()
    date = models.DateField()
    memo = models.CharField(max_length=200, blank=True, default="")
    source = models.CharField(max_length=20)
    source_ref = models.CharField(max_length=100, blank=True, default="")
    reverses = models.UUIDField(null=True, blank=True)
    reversed_by = models.UUIDField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "finance_entry"
        constraints = [
            models.UniqueConstraint(fields=["container_id", "number"], name="finance_entry_number"),
            models.UniqueConstraint(fields=["container_id", "source", "source_ref"], name="finance_entry_source",
                                    condition=~models.Q(source_ref="")),
        ]
        indexes = [models.Index(fields=["container_id", "-id"], name="finance_entry_place"),
                   models.Index(fields=["created_by"], name="finance_entry_person")]


class Line(models.Model):
    entry = models.ForeignKey(Entry, on_delete=models.PROTECT, related_name="lines")
    account_id = models.UUIDField()
    debit = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    credit = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    memo = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "finance_line"
        indexes = [models.Index(fields=["account_id", "-id"], name="finance_line_account")]


class Request(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    kind = models.CharField(max_length=10)
    account_id = models.UUIDField()
    payment_id = models.UUIDField(null=True, blank=True)
    memo = models.CharField(max_length=200, blank=True, default="")
    status = models.CharField(max_length=10)
    entry_id = models.UUIDField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "finance_request"
        indexes = [models.Index(fields=["container_id", "-id"], name="finance_request_place"),
                   models.Index(fields=["payment_id"], name="finance_request_payment")]
