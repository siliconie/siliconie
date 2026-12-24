from django.db import models

from siliconie.kernel import new_id


class Period(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=60)
    kind = models.CharField(max_length=10)
    start_on = models.DateField()
    end_on = models.DateField()
    parent_id = models.UUIDField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=10)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "academics_period"


class Programme(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    level = models.CharField(max_length=40, blank=True, default="")
    stages = models.PositiveSmallIntegerField(default=1)
    stage_label = models.CharField(max_length=20, blank=True, default="")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "academics_programme"
        constraints = [models.UniqueConstraint(fields=["container_id", "code"], name="academics_programme_code")]


class Subject(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "academics_subject"
        constraints = [models.UniqueConstraint(fields=["container_id", "code"], name="academics_subject_code")]


class Entry(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    programme_id = models.UUIDField(db_index=True)
    subject_id = models.UUIDField(db_index=True)
    stage = models.PositiveSmallIntegerField()
    required = models.BooleanField(default=True)
    credits = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    prerequisites = models.JSONField(default=list, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "academics_entry"
        constraints = [models.UniqueConstraint(fields=["programme_id", "stage", "subject_id"],
                                               name="academics_entry_once")]


class ClassGroup(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    period_id = models.UUIDField(db_index=True)
    programme_id = models.UUIDField(db_index=True)
    stage = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=60)
    label = models.CharField(max_length=20, blank=True, default="")
    teacher_id = models.UUIDField(null=True, blank=True, db_index=True)
    capacity = models.PositiveIntegerField(null=True, blank=True)
    room = models.CharField(max_length=40, blank=True, default="")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "academics_class"
        constraints = [models.UniqueConstraint(fields=["period_id", "name"], name="academics_class_name")]


class Teaching(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    class_id = models.UUIDField(db_index=True)
    subject_id = models.UUIDField(db_index=True)
    teacher_id = models.UUIDField(null=True, blank=True, db_index=True)
    hours = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "academics_teaching"
        constraints = [models.UniqueConstraint(fields=["class_id", "subject_id"], name="academics_teaching_once")]
