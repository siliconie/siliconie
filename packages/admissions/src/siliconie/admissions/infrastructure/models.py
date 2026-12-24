from django.db import models

from siliconie.kernel import new_id


class Intake(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    programme_id = models.UUIDField(db_index=True)
    stage = models.PositiveSmallIntegerField()
    period_id = models.UUIDField(db_index=True)
    opens_on = models.DateField(null=True, blank=True)
    closes_on = models.DateField(null=True, blank=True)
    seats = models.PositiveIntegerField(null=True, blank=True)
    requirements = models.TextField(blank=True, default="")
    status = models.CharField(max_length=10)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "admissions_intake"


class Application(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    intake = models.ForeignKey(Intake, on_delete=models.PROTECT, related_name="+")
    number = models.CharField(max_length=20)
    name = models.CharField(max_length=120)
    applied_by = models.UUIDField(db_index=True)
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    date_of_birth = models.DateField(null=True, blank=True)
    sex = models.CharField(max_length=10, blank=True, default="")
    email = models.CharField(max_length=200, blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    previous_school = models.CharField(max_length=200, blank=True, default="")
    guardian_name = models.CharField(max_length=120, blank=True, default="")
    guardian_relation = models.CharField(max_length=40, blank=True, default="")
    guardian_phone = models.CharField(max_length=20, blank=True, default="")
    guardian_email = models.CharField(max_length=200, blank=True, default="")
    statement = models.TextField(blank=True, default="")
    status = models.CharField(max_length=12, db_index=True)
    score = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    note = models.TextField(blank=True, default="")
    reason = models.TextField(blank=True, default="")
    offer_expires_on = models.DateField(null=True, blank=True)
    reviewed_by = models.UUIDField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True)
    changed_at = models.DateTimeField(null=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "admissions_application"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="admissions_number")]
