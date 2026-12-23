from django.db import models

from siliconie.kernel import new_id


class Points(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    code = models.CharField(max_length=30)
    name = models.CharField(max_length=120)
    transferable = models.BooleanField(default=False)
    most = models.IntegerField(null=True, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "rewards_points"
        constraints = [models.UniqueConstraint(fields=["container_id", "code"], name="rewards_points_code")]


class Balance(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    points_id = models.UUIDField()
    person_id = models.UUIDField(db_index=True)
    balance = models.IntegerField(default=0)

    class Meta:
        db_table = "rewards_balance"
        constraints = [models.UniqueConstraint(fields=["points_id", "person_id"], name="rewards_balance_one")]


class Entry(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    points_id = models.UUIDField()
    person_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=10)
    amount = models.IntegerField()
    balance = models.IntegerField()
    reason = models.CharField(max_length=300, blank=True, default="")
    key = models.CharField(max_length=120, blank=True, default="")
    by = models.UUIDField(null=True, blank=True)
    other_id = models.UUIDField(null=True, blank=True)
    redemption_id = models.UUIDField(null=True, blank=True)
    at = models.DateTimeField(null=True)

    class Meta:
        db_table = "rewards_entry"
        constraints = [models.UniqueConstraint(fields=["points_id", "key"], condition=~models.Q(key=""),
                                               name="rewards_entry_once")]


class Offer(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    points_id = models.UUIDField()
    name = models.CharField(max_length=120)
    price = models.IntegerField()
    description = models.TextField(blank=True, default="")
    stock = models.IntegerField(null=True, blank=True)
    per_person = models.IntegerField(null=True, blank=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "rewards_offer"


class Redemption(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    offer_id = models.UUIDField(db_index=True)
    points_id = models.UUIDField()
    person_id = models.UUIDField(db_index=True)
    price = models.IntegerField()
    status = models.CharField(max_length=10)
    created_at = models.DateTimeField(null=True)
    given_at = models.DateTimeField(null=True, blank=True)
    given_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "rewards_redemption"
