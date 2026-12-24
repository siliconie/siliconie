from django.db import models

from siliconie.kernel import new_id


class Course(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=120)
    summary = models.TextField(blank=True, default="")
    picture = models.CharField(max_length=500, blank=True, default="")
    in_order = models.BooleanField(default=True)
    open_to_enrol = models.BooleanField(default=True)
    status = models.CharField(max_length=10, db_index=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "courses_course"


class Unit(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="+")
    title = models.CharField(max_length=120)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "courses_unit"


class Lesson(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="+")
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=160)
    kind = models.CharField(max_length=10)
    body = models.TextField(blank=True, default="")
    video = models.CharField(max_length=500, blank=True, default="")
    quiz_id = models.UUIDField(null=True, blank=True, db_index=True)
    minutes = models.PositiveSmallIntegerField(null=True, blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "courses_lesson"


class Learner(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="+")
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    status = models.CharField(max_length=10)
    started_at = models.DateTimeField(null=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    last_lesson_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "courses_learner"
        constraints = [models.UniqueConstraint(fields=["course", "person_id"], name="courses_learner_once")]


class Done(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    learner = models.ForeignKey(Learner, on_delete=models.CASCADE, related_name="+")
    lesson_id = models.UUIDField(db_index=True)
    at = models.DateTimeField(null=True)

    class Meta:
        db_table = "courses_done"
        constraints = [models.UniqueConstraint(fields=["learner", "lesson_id"], name="courses_done_once")]
