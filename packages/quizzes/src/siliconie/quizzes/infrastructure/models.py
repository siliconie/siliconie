from django.db import models

from siliconie.kernel import new_id


class Quiz(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    mode = models.CharField(max_length=10)
    items = models.JSONField(default=list)
    pool_id = models.UUIDField(null=True, blank=True, db_index=True)
    draw = models.PositiveSmallIntegerField(default=10)
    shuffle = models.BooleanField(default=True)
    minutes = models.PositiveSmallIntegerField(null=True, blank=True)
    tries = models.PositiveSmallIntegerField(default=1)
    pass_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    feedback = models.CharField(max_length=14)
    show_answers = models.BooleanField(default=True)
    opens_at = models.DateTimeField(null=True, blank=True)
    closes_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, db_index=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "quizzes_quiz"


class Attempt(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="+")
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    number = models.PositiveSmallIntegerField(default=1)
    questions = models.JSONField(default=list)
    status = models.CharField(max_length=12, db_index=True)
    started_at = models.DateTimeField(null=True)
    deadline = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    ran_out = models.BooleanField(default=False)
    score = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    possible = models.DecimalField(max_digits=9, decimal_places=2, default=0)
    percent = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    passed = models.BooleanField(null=True, blank=True)

    class Meta:
        db_table = "quizzes_attempt"


class Response(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="+")
    question_id = models.UUIDField(db_index=True)
    value = models.JSONField(default=dict)
    answered = models.BooleanField(default=False)
    correct = models.BooleanField(null=True, blank=True)
    points = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    needs_marking = models.BooleanField(default=False)
    comment = models.TextField(blank=True, default="")
    marked_by = models.UUIDField(null=True, blank=True)
    at = models.DateTimeField(null=True)

    class Meta:
        db_table = "quizzes_response"
        constraints = [models.UniqueConstraint(fields=["attempt", "question_id"], name="quizzes_response_once")]
