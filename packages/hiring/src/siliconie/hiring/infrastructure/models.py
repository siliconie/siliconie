from django.db import models

from siliconie.kernel import new_id


class Opening(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=200)
    position_id = models.UUIDField(null=True, blank=True)
    description = models.TextField(blank=True, default="")
    location = models.CharField(max_length=200, blank=True, default="")
    employment_type = models.CharField(max_length=12, default="full_time")
    headcount = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=10, db_index=True)
    public = models.BooleanField(default=True)
    closes_on = models.DateField(null=True, blank=True)
    stages = models.JSONField(default=list)
    criteria = models.JSONField(default=list, blank=True)
    questions = models.JSONField(default=list, blank=True)
    hiring_manager_id = models.UUIDField(null=True, blank=True)
    pay_min = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    pay_max = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True, default="")
    created_at = models.DateTimeField(null=True)
    opened_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hiring_opening"


class Candidate(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=200)
    email = models.CharField(max_length=200, blank=True, default="", db_index=True)
    phone = models.CharField(max_length=30, blank=True, default="")
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    source = models.CharField(max_length=100, blank=True, default="")
    links = models.JSONField(default=list, blank=True)
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "hiring_candidate"


class Application(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    opening = models.ForeignKey(Opening, on_delete=models.CASCADE, related_name="+")
    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="+")
    stage = models.CharField(max_length=30)
    status = models.CharField(max_length=10)
    answers = models.JSONField(default=list, blank=True)
    cover_note = models.TextField(blank=True, default="")
    reason = models.CharField(max_length=1000, blank=True, default="")
    history = models.JSONField(default=list, blank=True)
    applied_at = models.DateTimeField(null=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hiring_application"
        constraints = [models.UniqueConstraint(fields=["opening", "candidate"], name="hiring_applies_once")]


class Interview(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="+")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    kind = models.CharField(max_length=12)
    where = models.CharField(max_length=500, blank=True, default="")
    interviewers = models.JSONField(default=list)
    status = models.CharField(max_length=10)
    sheet_id = models.UUIDField(null=True, blank=True)
    score = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    feedback = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "hiring_interview"


class Offer(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="+")
    pay = models.DecimalField(max_digits=15, decimal_places=2)
    currency = models.CharField(max_length=3)
    start_on = models.DateField()
    expires_on = models.DateField()
    terms = models.TextField(blank=True, default="")
    status = models.CharField(max_length=10)
    sent_at = models.DateTimeField(null=True, blank=True)
    answered_at = models.DateTimeField(null=True, blank=True)
    answer_note = models.CharField(max_length=2000, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "hiring_offer"
