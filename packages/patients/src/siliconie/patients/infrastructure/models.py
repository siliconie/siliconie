from django.db import models

from siliconie.kernel import new_id


class Patient(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=40)
    name = models.CharField(max_length=160)
    sex = models.CharField(max_length=10, default="unknown")
    date_of_birth = models.DateField(null=True, blank=True)
    phone = models.CharField(max_length=20, blank=True, default="")
    email = models.CharField(max_length=200, blank=True, default="")
    address = models.CharField(max_length=300, blank=True, default="")
    national_id = models.CharField(max_length=40, blank=True, default="")
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    next_of_kin = models.JSONField(default=list)
    blood_group = models.CharField(max_length=3, blank=True, default="")
    allergies = models.JSONField(default=list)
    conditions = models.JSONField(default=list)
    notes = models.TextField(blank=True, default="")
    active = models.BooleanField(default=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    changed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "patients_patient"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="patients_number_once")]


class Access(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    patient_id = models.UUIDField(db_index=True)
    by = models.UUIDField(null=True, blank=True, db_index=True)
    what = models.CharField(max_length=12)
    at = models.DateTimeField()
    note = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "patients_access"
        indexes = [models.Index(fields=["patient_id", "at"], name="patients_access_at")]


class Counter(models.Model):
    """The last number given to a patient at each place."""

    container_id = models.UUIDField(primary_key=True)
    last = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "patients_counter"
