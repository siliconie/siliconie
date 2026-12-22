from django.db import models

from siliconie.kernel import new_id


class Kind(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=60)
    paid = models.BooleanField(default=True)
    days_a_year = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    carry_most = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    notice_days = models.PositiveSmallIntegerField(default=0)
    may_go_below = models.BooleanField(default=False)
    half_days = models.BooleanField(default=True)
    archived = models.BooleanField(default=False)

    class Meta:
        db_table = "leave_kind"


class Balance(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    kind = models.ForeignKey(Kind, on_delete=models.CASCADE, related_name="+")
    year = models.PositiveSmallIntegerField()
    allowance = models.DecimalField(max_digits=5, decimal_places=1)
    carried = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    adjustment = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    note = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        db_table = "leave_balance"
        constraints = [models.UniqueConstraint(fields=["container_id", "person_id", "kind", "year"],
                                               name="leave_balance_once")]


class Holiday(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    day = models.DateField()
    name = models.CharField(max_length=80)

    class Meta:
        db_table = "leave_holiday"
        constraints = [models.UniqueConstraint(fields=["container_id", "day"], name="leave_holiday_once")]


class Request(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    kind = models.ForeignKey(Kind, on_delete=models.PROTECT, related_name="+")
    start_on = models.DateField()
    end_on = models.DateField()
    days = models.DecimalField(max_digits=5, decimal_places=1)
    start_half = models.BooleanField(default=False)
    end_half = models.BooleanField(default=False)
    reason = models.CharField(max_length=1000, blank=True, default="")
    status = models.CharField(max_length=10)
    approver_id = models.UUIDField(null=True, blank=True, db_index=True)
    via = models.CharField(max_length=10)
    decided_by = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=1000, blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "leave_request"
        indexes = [models.Index(fields=["container_id", "start_on"], name="leave_request_by_day")]
