from django.db import models

from siliconie.kernel import new_id


class Line(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=10)
    name = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    currency = models.CharField(max_length=3)
    frequency = models.CharField(max_length=12)
    start_on = models.DateField()
    end_on = models.DateField(null=True, blank=True)
    change_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "compensation_line"
        indexes = [models.Index(fields=["container_id", "person_id"], name="compensation_line_person")]


class Change(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=10)
    reason = models.CharField(max_length=12)
    note = models.CharField(max_length=2000, blank=True, default="")
    name = models.CharField(max_length=100, blank=True, default="")
    amount = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True, default="")
    frequency = models.CharField(max_length=12, default="monthly")
    start_on = models.DateField(null=True, blank=True)
    end_on = models.DateField(null=True, blank=True)
    ends_line_id = models.UUIDField(null=True, blank=True)
    status = models.CharField(max_length=10, db_index=True)
    proposed_by = models.UUIDField(null=True, blank=True)
    decided_by = models.UUIDField(null=True, blank=True)
    decision_note = models.CharField(max_length=2000, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    outside_range = models.BooleanField(default=False)

    class Meta:
        db_table = "compensation_change"


class Plan(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=200)
    type = models.CharField(max_length=12)
    description = models.TextField(blank=True, default="")
    provider = models.CharField(max_length=200, blank=True, default="")
    cost = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True, default="")
    employer_share = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    dependants = models.PositiveSmallIntegerField(default=0)
    self_enrol = models.BooleanField(default=False)
    status = models.CharField(max_length=10)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "compensation_plan"


class Benefit(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="+")
    person_id = models.UUIDField(db_index=True)
    start_on = models.DateField()
    end_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10)
    dependants = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "compensation_benefit"
