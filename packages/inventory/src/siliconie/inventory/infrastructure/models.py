from django.db import models
from django.db.models import Q

from siliconie.kernel.ids import new_id

MONEY = {"max_digits": 18, "decimal_places": 2}
QTY = {"max_digits": 16, "decimal_places": 3}


class Inventory(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    name = models.CharField(max_length=100)
    main = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "inventory_inventory"
        indexes = [models.Index(fields=["container_id", "position"], name="inventory_inventory_place")]


class Category(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    inventory_id = models.UUIDField()
    parent_id = models.UUIDField(null=True, blank=True)
    name = models.CharField(max_length=100)
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "inventory_category"
        indexes = [models.Index(fields=["container_id", "inventory_id"], name="inventory_category_place")]


class Field(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    key = models.CharField(max_length=40)
    label = models.CharField(max_length=80)
    kind = models.CharField(max_length=10, default="text")
    choices = models.JSONField(default=list, blank=True)
    required = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "inventory_field"
        constraints = [models.UniqueConstraint(fields=["container_id", "key"], name="inventory_field_key")]


class Item(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    inventory_id = models.UUIDField()
    category_id = models.UUIDField(null=True, blank=True)
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=40)
    status = models.CharField(max_length=10, default="draft")
    currency = models.CharField(max_length=3)
    description = models.TextField(blank=True, default="")
    pictures = models.JSONField(default=list, blank=True)
    media = models.JSONField(default=list, blank=True)
    tags = models.JSONField(default=list, blank=True)
    brand = models.CharField(max_length=100, blank=True, default="")
    unit = models.CharField(max_length=32, blank=True, default="")
    attributes = models.JSONField(default=dict, blank=True)
    options = models.JSONField(default=list, blank=True)
    tracked = models.BooleanField(default=False)
    batches = models.BooleanField(default=False)
    components = models.JSONField(default=list, blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_by = models.UUIDField()
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "inventory_item"
        indexes = [
            models.Index(fields=["container_id", "status"], name="inventory_item_place"),
            models.Index(fields=["inventory_id"], name="inventory_item_inventory"),
            models.Index(fields=["category_id"], name="inventory_item_category"),
        ]


class Variant(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    item_id = models.UUIDField()
    container_id = models.UUIDField()
    inventory_id = models.UUIDField()  # the item's, kept here so a SKU is unique inside its inventory
    options = models.JSONField(default=dict, blank=True)
    sku = models.CharField(max_length=64, blank=True, default="")
    barcode = models.CharField(max_length=64, blank=True, default="")
    base_price = models.DecimalField(**MONEY, default=0)
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    transport = models.DecimalField(**MONEY, default=0)
    price = models.DecimalField(**MONEY, default=0)
    cost = models.DecimalField(**MONEY, null=True, blank=True)
    default = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    position = models.PositiveIntegerField(default=0)
    on_hand = models.DecimalField(**QTY, default=0)
    reserved = models.DecimalField(**QTY, default=0)
    reorder_level = models.DecimalField(**QTY, null=True, blank=True)
    alerted = models.CharField(max_length=4, default="ok")
    picture = models.CharField(max_length=36, blank=True, default="")

    class Meta:
        db_table = "inventory_variant"
        indexes = [
            models.Index(fields=["item_id", "position"], name="inventory_variant_item"),
            models.Index(fields=["container_id", "barcode"], name="inventory_variant_barcode"),
        ]
        constraints = [models.UniqueConstraint(fields=["inventory_id", "sku"], condition=~Q(sku=""),
                                               name="inventory_variant_sku")]


class PriceChange(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    variant_id = models.UUIDField()
    container_id = models.UUIDField()
    base_price = models.DecimalField(**MONEY)
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2)
    transport = models.DecimalField(**MONEY)
    price = models.DecimalField(**MONEY)
    cost = models.DecimalField(**MONEY, null=True, blank=True)
    by = models.UUIDField(null=True, blank=True)
    at = models.DateTimeField()
    note = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "inventory_price_change"
        indexes = [models.Index(fields=["variant_id", "at"], name="inventory_price_variant")]


class Movement(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    variant_id = models.UUIDField()
    container_id = models.UUIDField()
    kind = models.CharField(max_length=12)
    delta = models.DecimalField(**QTY)
    balance_after = models.DecimalField(**QTY)
    batch_id = models.UUIDField(null=True, blank=True)
    reference = models.CharField(max_length=80, blank=True, default="")
    note = models.CharField(max_length=200, blank=True, default="")
    by = models.UUIDField(null=True, blank=True)
    at = models.DateTimeField(null=True)

    class Meta:
        db_table = "inventory_movement"
        indexes = [
            models.Index(fields=["variant_id", "id"], name="inventory_movement_variant"),
            models.Index(fields=["container_id", "reference"], name="inventory_movement_reference"),
        ]


class Batch(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    variant_id = models.UUIDField()
    container_id = models.UUIDField()
    lot = models.CharField(max_length=64)
    expiry_date = models.DateField(null=True, blank=True)
    on_hand = models.DecimalField(**QTY, default=0)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "inventory_batch"
        indexes = [models.Index(fields=["container_id", "expiry_date"], name="inventory_batch_expiry")]
        constraints = [models.UniqueConstraint(fields=["variant_id", "lot"], name="inventory_batch_lot")]


class Booking(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    item_id = models.UUIDField()
    variant_id = models.UUIDField()
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    quantity = models.DecimalField(**QTY)
    reference = models.CharField(max_length=80)
    person = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=10, default="held")
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "inventory_booking"
        indexes = [
            models.Index(fields=["item_id", "starts_at"], name="inventory_booking_slot"),
            models.Index(fields=["container_id", "reference"], name="inventory_booking_ref"),
            models.Index(fields=["container_id", "starts_at"], name="inventory_booking_day"),
        ]


class Reservation(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    reference = models.CharField(max_length=80)
    variant_id = models.UUIDField()
    quantity = models.DecimalField(**QTY)
    expires_at = models.DateTimeField()
    status = models.CharField(max_length=10, default="held")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "inventory_reservation"
        indexes = [
            models.Index(fields=["container_id", "reference"], name="inventory_reservation_ref"),
            models.Index(fields=["status", "expires_at"], name="inventory_reservation_due"),
        ]


class Deliverable(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    item_id = models.UUIDField()
    container_id = models.UUIDField()
    variant_id = models.UUIDField(null=True, blank=True)
    kind = models.CharField(max_length=8)
    label = models.CharField(max_length=120, blank=True, default="")
    file_id = models.UUIDField(null=True, blank=True)
    url = models.CharField(max_length=2000, blank=True, default="")
    downloads = models.PositiveIntegerField(null=True, blank=True)
    days = models.PositiveIntegerField(null=True, blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "inventory_deliverable"
        indexes = [models.Index(fields=["item_id", "position"], name="inventory_deliverable_item")]


class Key(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    deliverable_id = models.UUIDField()
    container_id = models.UUIDField()
    value = models.CharField(max_length=500)
    grant_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "inventory_key"
        indexes = [models.Index(fields=["deliverable_id", "grant_id"], name="inventory_key_pool")]
        constraints = [models.UniqueConstraint(fields=["deliverable_id", "value"], name="inventory_key_value")]


class Grant(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    deliverable_id = models.UUIDField()
    item_id = models.UUIDField()
    container_id = models.UUIDField()
    person = models.UUIDField()
    reference = models.CharField(max_length=80)
    key_id = models.UUIDField(null=True, blank=True)
    downloads = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked = models.BooleanField(default=False)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "inventory_grant"
        indexes = [
            models.Index(fields=["person", "id"], name="inventory_grant_person"),
            models.Index(fields=["container_id", "reference"], name="inventory_grant_reference"),
        ]
        constraints = [models.UniqueConstraint(fields=["deliverable_id", "reference"], name="inventory_grant_once")]
