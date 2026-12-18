"""Commerce's tables."""
from __future__ import annotations

from django.db import models

MONEY = {"max_digits": 16, "decimal_places": 2}
QTY = {"max_digits": 12, "decimal_places": 3}


class CartLine(models.Model):
    id = models.UUIDField(primary_key=True)
    person = models.UUIDField(db_index=True)
    offer_type = models.CharField(max_length=80, default="inventory.variant")
    offer_id = models.UUIDField()
    container_id = models.UUIDField()
    quantity = models.DecimalField(**QTY)
    added_at = models.DateTimeField(null=True)
    slot = models.DateTimeField(null=True, blank=True)

    class Meta:
        app_label = "siliconie_commerce"
        db_table = "commerce_cart_line"
        constraints = [models.UniqueConstraint(fields=["person", "offer_type", "offer_id"], name="commerce_cart_once")]


class Order(models.Model):
    id = models.UUIDField(primary_key=True)
    number = models.CharField(max_length=20, unique=True)
    container_id = models.UUIDField(db_index=True)
    buyer = models.UUIDField(db_index=True)
    buyer_name = models.CharField(max_length=200, blank=True, default="")
    status = models.CharField(max_length=12, default="placed")
    currency = models.CharField(max_length=3, blank=True, default="")
    subtotal = models.DecimalField(**MONEY, default=0)
    shipping_fee = models.DecimalField(**MONEY, default=0)
    discount = models.DecimalField(**MONEY, default=0)
    discount_note = models.CharField(max_length=300, blank=True, default="")
    total = models.DecimalField(**MONEY, default=0)
    refunded = models.DecimalField(**MONEY, default=0)
    refund_due = models.DecimalField(**MONEY, default=0)
    method = models.CharField(max_length=10, default="none")
    address = models.JSONField(default=dict, blank=True)
    phone = models.CharField(max_length=30, blank=True, default="")
    note = models.CharField(max_length=500, blank=True, default="")
    eta_days = models.IntegerField(null=True, blank=True)
    pickup_code = models.CharField(max_length=10, blank=True, default="")
    invoice_id = models.UUIDField(null=True, blank=True)
    invoice_token = models.CharField(max_length=64, blank=True, default="")
    shipment_id = models.CharField(max_length=64, blank=True, default="")
    tracking_code = models.CharField(max_length=32, blank=True, default="")
    checkout = models.CharField(max_length=64, blank=True, default="")
    cancel_reason = models.CharField(max_length=300, blank=True, default="")
    placed_at = models.DateTimeField(null=True)
    expires_at = models.DateTimeField(null=True)
    paid_at = models.DateTimeField(null=True)
    fulfilled_at = models.DateTimeField(null=True)
    cancelled_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        app_label = "siliconie_commerce"
        db_table = "commerce_order"
        indexes = [models.Index(fields=["buyer", "checkout"], name="commerce_order_checkout"),
                   models.Index(fields=["container_id", "status"], name="commerce_order_place")]


class OrderLine(models.Model):
    id = models.UUIDField(primary_key=True)
    order_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField(db_index=True)
    offer_type = models.CharField(max_length=80, default="inventory.variant")
    offer_id = models.UUIDField()
    item_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=40, blank=True, default="")
    fulfilment = models.CharField(max_length=16)
    quantity = models.DecimalField(**QTY)
    unit_price = models.DecimalField(**MONEY)
    total = models.DecimalField(**MONEY)
    options = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=12, default="pending")
    detail = models.JSONField(default=dict, blank=True)
    returned = models.DecimalField(**QTY, default=0)
    position = models.IntegerField(default=0)
    completed_at = models.DateTimeField(null=True)

    class Meta:
        app_label = "siliconie_commerce"
        db_table = "commerce_order_line"


class Refund(models.Model):
    id = models.UUIDField(primary_key=True)
    order_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField()
    amount = models.DecimalField(**MONEY)
    method = models.CharField(max_length=60, blank=True, default="")
    reference = models.CharField(max_length=100, blank=True, default="")
    return_id = models.UUIDField(null=True, blank=True)
    by = models.UUIDField(null=True, blank=True)
    at = models.DateTimeField(null=True)
    status = models.CharField(max_length=10, default="done")
    payment_id = models.UUIDField(null=True, blank=True, db_index=True)
    detail = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        app_label = "siliconie_commerce"
        db_table = "commerce_refund"


class Return(models.Model):
    id = models.UUIDField(primary_key=True)
    order_id = models.UUIDField(db_index=True)
    line_id = models.UUIDField()
    container_id = models.UUIDField(db_index=True)
    person = models.UUIDField()
    quantity = models.DecimalField(**QTY)
    reason = models.TextField()
    status = models.CharField(max_length=12, default="requested")
    note = models.TextField(blank=True, default="")
    amount = models.DecimalField(**MONEY, default=0)
    created_at = models.DateTimeField(null=True)
    decided_at = models.DateTimeField(null=True)
    received_at = models.DateTimeField(null=True)
    refunded_at = models.DateTimeField(null=True)

    class Meta:
        app_label = "siliconie_commerce"
        db_table = "commerce_return"


class Review(models.Model):
    id = models.UUIDField(primary_key=True)
    line_id = models.UUIDField(unique=True)
    order_id = models.UUIDField()
    item_id = models.UUIDField(db_index=True)
    container_id = models.UUIDField(db_index=True)
    person = models.UUIDField(db_index=True)
    rating = models.SmallIntegerField()
    comment = models.TextField(blank=True, default="")
    reply = models.TextField(blank=True, default="")
    replied_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        app_label = "siliconie_commerce"
        db_table = "commerce_review"
