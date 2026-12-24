from django.db import models

from siliconie.kernel import new_id


class Project(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=20, blank=True, default="")
    description = models.TextField(blank=True, default="")
    goals = models.TextField(blank=True, default="")
    status = models.CharField(max_length=10, db_index=True)
    priority = models.CharField(max_length=10)
    start_on = models.DateField(null=True, blank=True)
    end_on = models.DateField(null=True, blank=True)
    budget = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default="TZS")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "projects_project"


class Member(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="+")
    person_id = models.UUIDField(db_index=True)
    role = models.CharField(max_length=10)
    added_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "projects_member"
        constraints = [models.UniqueConstraint(fields=["project", "person_id"], name="projects_one_member")]


class Milestone(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="+")
    title = models.CharField(max_length=200)
    due_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10)
    position = models.PositiveSmallIntegerField(default=0)
    reached_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "projects_milestone"


class Risk(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=10)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    impact = models.CharField(max_length=10)
    likelihood = models.CharField(max_length=10, blank=True, default="")
    status = models.CharField(max_length=10)
    plan = models.TextField(blank=True, default="")
    owner_id = models.UUIDField(null=True, blank=True)
    raised_by = models.UUIDField(null=True, blank=True)
    raised_at = models.DateTimeField(null=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "projects_risk"


class Cost(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="+")
    description = models.CharField(max_length=300)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    on = models.DateField()
    category = models.CharField(max_length=60, blank=True, default="")
    by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "projects_cost"
