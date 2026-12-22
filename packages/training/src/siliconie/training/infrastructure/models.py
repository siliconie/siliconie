from django.db import models

from siliconie.kernel import new_id


class Course(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    provider = models.CharField(max_length=200, blank=True, default="")
    mode = models.CharField(max_length=12, default="in_person")
    hours = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    cost = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True, default="")
    pass_mark = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    skills = models.JSONField(default=list, blank=True)
    certificate = models.JSONField(default=dict, blank=True)
    open_to_requests = models.BooleanField(default=True)
    status = models.CharField(max_length=10, db_index=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "training_course"


class Session(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="+")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    where = models.CharField(max_length=500, blank=True, default="")
    trainer = models.CharField(max_length=200, blank=True, default="")
    seats = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=10)
    note = models.CharField(max_length=2000, blank=True, default="")

    class Meta:
        db_table = "training_session"


class Enrolment(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="+")
    person_id = models.UUIDField(db_index=True)
    status = models.CharField(max_length=10)
    session = models.ForeignKey(Session, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    due_on = models.DateField(null=True, blank=True)
    reason = models.CharField(max_length=1000, blank=True, default="")
    added_by = models.UUIDField(null=True, blank=True)
    score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    certificate_id = models.UUIDField(null=True, blank=True)
    rating = models.PositiveSmallIntegerField(null=True, blank=True)
    comment = models.CharField(max_length=2000, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    decided_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "training_enrolment"
