from django.db import models

from siliconie.kernel import new_id


class Register(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    class_id = models.UUIDField(db_index=True)
    day = models.DateField(db_index=True)
    subject_id = models.UUIDField(null=True, blank=True)
    taken_by = models.UUIDField(null=True, blank=True)
    taken_at = models.DateTimeField(null=True)
    changed_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "registers_register"
        constraints = [
            models.UniqueConstraint(fields=["class_id", "day", "subject_id"], name="registers_once_a_lesson"),
            models.UniqueConstraint(fields=["class_id", "day"], condition=models.Q(subject_id__isnull=True),
                                    name="registers_once_a_day")]


class Mark(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    register = models.ForeignKey(Register, on_delete=models.CASCADE, related_name="+")
    student_id = models.UUIDField(db_index=True)
    status = models.CharField(max_length=10)
    minutes_late = models.PositiveSmallIntegerField(null=True, blank=True)
    note = models.CharField(max_length=500, blank=True, default="")
    told = models.BooleanField(default=False)

    class Meta:
        db_table = "registers_mark"
        constraints = [models.UniqueConstraint(fields=["register", "student_id"], name="registers_mark_once")]
