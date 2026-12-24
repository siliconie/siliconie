from django.db import models

from siliconie.kernel import new_id


class Task(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=300)
    description = models.TextField(blank=True, default="")
    scope_kind = models.CharField(max_length=60, blank=True, default="")
    scope_id = models.UUIDField(null=True, blank=True)
    group_id = models.UUIDField(null=True, blank=True)
    parent_id = models.UUIDField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=10)
    priority = models.CharField(max_length=10)
    assignees = models.JSONField(default=list, blank=True)
    start_on = models.DateField(null=True, blank=True)
    due_on = models.DateField(null=True, blank=True)
    checklist = models.JSONField(default=list, blank=True)
    tags = models.JSONField(default=list, blank=True)
    estimate_hours = models.DecimalField(max_digits=7, decimal_places=1, null=True, blank=True)
    position = models.PositiveIntegerField(default=0)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "tasks_task"
        indexes = [models.Index(fields=["container_id", "scope_kind", "scope_id"], name="tasks_scope")]


class Assignment(models.Model):
    """Who does a task, kept apart too so 'my tasks' is one indexed look-up."""

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="+")
    person_id = models.UUIDField(db_index=True)

    class Meta:
        db_table = "tasks_assignment"
        constraints = [models.UniqueConstraint(fields=["task", "person_id"], name="tasks_one_assignment")]


class Link(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="+")
    needs = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="+")

    class Meta:
        db_table = "tasks_link"
        constraints = [models.UniqueConstraint(fields=["task", "needs"], name="tasks_one_link")]


class Entry(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    task = models.ForeignKey(Task, on_delete=models.PROTECT, related_name="+")
    person_id = models.UUIDField(db_index=True)
    on = models.DateField()
    minutes = models.PositiveIntegerField()
    note = models.CharField(max_length=500, blank=True, default="")
    billable = models.BooleanField(default=False)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "tasks_entry"
