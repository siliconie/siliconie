from django.db import models

from siliconie.kernel import new_id


class Skill(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=80)
    category = models.CharField(max_length=60, blank=True, default="")
    description = models.CharField(max_length=1000, blank=True, default="")
    archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "skills_skill"


class Held(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person_id = models.UUIDField(db_index=True)
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="+")
    level = models.PositiveSmallIntegerField()
    since = models.DateField(null=True, blank=True)
    evidence = models.CharField(max_length=1000, blank=True, default="")
    verified_by = models.UUIDField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "skills_held"
        constraints = [models.UniqueConstraint(fields=["container_id", "person_id", "skill"], name="skills_held_once")]


class Need(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    target_type = models.CharField(max_length=40)
    target_id = models.CharField(max_length=64)
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="+")
    level = models.PositiveSmallIntegerField()
    required = models.BooleanField(default=True)

    class Meta:
        db_table = "skills_need"
        indexes = [models.Index(fields=["target_type", "target_id"], name="skills_need_of_target")]
        constraints = [models.UniqueConstraint(fields=["target_type", "target_id", "skill"], name="skills_need_once")]
