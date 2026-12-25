from django.db import models

from siliconie.kernel import new_id


class Order(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.PositiveIntegerField()
    channel = models.CharField(max_length=10, default="dine_in")
    label = models.CharField(max_length=80, blank=True, default="")
    status = models.CharField(max_length=10, db_index=True, default="new")
    note = models.CharField(max_length=300, blank=True, default="")
    lines = models.JSONField(default=list, blank=True)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    cost = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    paid = models.BooleanField(default=False)
    method = models.CharField(max_length=14, blank=True, default="")
    reference = models.CharField(max_length=64, blank=True, default="")
    taken_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True, db_index=True)
    ready_at = models.DateTimeField(null=True, blank=True)
    served_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        db_table = "kitchen_order"
        constraints = [
            models.UniqueConstraint(fields=["container_id", "number"], name="kitchen_number_once"),
            models.UniqueConstraint(fields=["container_id", "reference"], condition=~models.Q(reference=""),
                                    name="kitchen_reference_once"),
        ]


class Counter(models.Model):
    container_id = models.UUIDField(primary_key=True)
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "kitchen_counter"
