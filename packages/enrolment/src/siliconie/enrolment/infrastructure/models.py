from django.db import models

from siliconie.kernel import new_id


class Student(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    number = models.CharField(max_length=30)
    name = models.CharField(max_length=120)
    date_of_birth = models.DateField(null=True, blank=True)
    sex = models.CharField(max_length=10, blank=True, default="")
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    email = models.CharField(max_length=200, blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    active = models.BooleanField(default=True)
    application_id = models.UUIDField(null=True, blank=True, unique=True)
    joined_on = models.DateField(null=True, blank=True)
    left_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "enrolment_student"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="enrolment_student_number")]


class Guardian(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="+")
    name = models.CharField(max_length=120)
    relation = models.CharField(max_length=40, blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    email = models.CharField(max_length=200, blank=True, default="")
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    primary = models.BooleanField(default=False)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "enrolment_guardian"


class Enrolment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="+")
    programme_id = models.UUIDField(db_index=True)
    stage = models.PositiveSmallIntegerField()
    period_id = models.UUIDField(db_index=True)
    status = models.CharField(max_length=12)
    reason = models.TextField(blank=True, default="")
    started_on = models.DateField(null=True, blank=True)
    ended_on = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "enrolment_enrolment"


class Placement(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="+")
    enrolment = models.ForeignKey(Enrolment, on_delete=models.CASCADE, related_name="+")
    class_id = models.UUIDField(db_index=True)
    period_id = models.UUIDField(db_index=True)
    status = models.CharField(max_length=10)
    placed_on = models.DateField(null=True, blank=True)
    ended_on = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "enrolment_placement"
