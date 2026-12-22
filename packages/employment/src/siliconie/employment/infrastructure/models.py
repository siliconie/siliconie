from django.db import models

from siliconie.kernel import new_id


class Employee(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=30)
    work_email = models.CharField(max_length=200, blank=True, default="")
    work_phone = models.CharField(max_length=20, blank=True, default="")
    birth_day = models.DateField(null=True, blank=True)
    national_id = models.CharField(max_length=40, blank=True, default="")
    emergency_name = models.CharField(max_length=120, blank=True, default="")
    emergency_phone = models.CharField(max_length=20, blank=True, default="")
    note = models.TextField(blank=True, default="")
    status = models.CharField(max_length=10)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "employment_employee"
        constraints = [
            models.UniqueConstraint(fields=["container_id", "person_id"], name="employment_employee_once"),
            models.UniqueConstraint(fields=["container_id", "number"], name="employment_number_once"),
        ]


class Employment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="+")
    position_id = models.UUIDField(db_index=True)
    manager_id = models.UUIDField(null=True, blank=True, db_index=True)
    type = models.CharField(max_length=12)
    arrangement = models.CharField(max_length=10)
    start_on = models.DateField(null=True)
    end_on = models.DateField(null=True, blank=True)
    end_reason = models.CharField(max_length=20, blank=True, default="")
    status = models.CharField(max_length=10)
    granted = models.JSONField(default=list)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "employment_employment"


class Contract(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    employment = models.ForeignKey(Employment, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=15)
    title = models.CharField(max_length=120, blank=True, default="")
    terms = models.TextField(blank=True, default="")
    start_on = models.DateField(null=True)
    end_on = models.DateField(null=True, blank=True)
    signed_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "employment_contract"


class Event(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    employment = models.ForeignKey(Employment, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=15)
    on = models.DateField()
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)
    note = models.TextField(blank=True, default="")
    by = models.UUIDField(null=True, blank=True, db_index=True)
    at = models.DateTimeField(null=True)

    class Meta:
        db_table = "employment_event"


class Warning(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="+")
    level = models.CharField(max_length=10)
    reason = models.TextField()
    issued_on = models.DateField()
    expires_on = models.DateField(null=True, blank=True)
    by = models.UUIDField(null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    withdrawn = models.BooleanField(default=False)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "employment_warning"


class Sequence(models.Model):
    """The last staff number given in a place."""

    container_id = models.UUIDField(primary_key=True)
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "employment_sequence"
