from django.db import models

from siliconie.kernel import new_id


class Vaccine(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=120)
    weeks = models.JSONField(default=list)
    active = models.BooleanField(default=True)

    class Meta:
        db_table = "immunisations_vaccine"
        constraints = [models.UniqueConstraint(fields=["container_id", "code"], name="immunisations_vaccine_code")]


class Enrolment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    patient_id = models.UUIDField()
    enrolled_by = models.UUIDField(null=True, blank=True)
    enrolled_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "immunisations_enrolment"
        constraints = [models.UniqueConstraint(fields=["container_id", "patient_id"],
                                               name="immunisations_enrolment_once")]


class Dose(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    patient_id = models.UUIDField(db_index=True)
    vaccine_id = models.UUIDField()
    code = models.CharField(max_length=20)
    dose = models.PositiveSmallIntegerField()
    given_on = models.DateField()
    batch = models.CharField(max_length=40, blank=True, default="")
    site = models.CharField(max_length=12, default="other")
    notes = models.TextField(blank=True, default="")
    status = models.CharField(max_length=8, default="given")
    void_reason = models.CharField(max_length=300, blank=True, default="")
    by = models.UUIDField(null=True, blank=True)
    at = models.DateTimeField(null=True)

    class Meta:
        db_table = "immunisations_dose"
        indexes = [models.Index(fields=["container_id", "given_on"], name="immunisations_dose_day")]
