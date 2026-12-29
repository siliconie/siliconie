from django.db import models

from siliconie.kernel import new_id


class Template(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=60, db_index=True)
    name = models.CharField(max_length=200)
    summary = models.CharField(max_length=300, blank=True, default="")
    description = models.TextField(blank=True, default="")
    tags = models.JSONField(default=list, blank=True)
    visibility = models.CharField(max_length=10)
    status = models.CharField(max_length=10, db_index=True)
    version = models.PositiveIntegerField(default=0)
    draft = models.JSONField(default=dict, blank=True)
    copied_from = models.UUIDField(null=True, blank=True)
    uses = models.PositiveIntegerField(default=0)
    hidden_at = models.DateTimeField(null=True, blank=True)
    hidden_reason = models.CharField(max_length=500, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "templates_template"


class Version(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    template = models.ForeignKey(Template, on_delete=models.CASCADE, related_name="+")
    number = models.PositiveIntegerField()
    payload = models.JSONField(default=dict)
    notes = models.CharField(max_length=2000, blank=True, default="")
    published_by = models.UUIDField(null=True, blank=True)
    published_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "templates_version"
        constraints = [models.UniqueConstraint(fields=["template", "number"], name="templates_one_number")]


class Made(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    template = models.ForeignKey(Template, on_delete=models.CASCADE, related_name="+")
    number = models.PositiveIntegerField()
    container_id = models.UUIDField(db_index=True)
    thing_id = models.CharField(max_length=100)
    label = models.CharField(max_length=200, blank=True, default="")
    by = models.UUIDField(null=True, blank=True)
    at = models.DateTimeField(null=True)

    class Meta:
        db_table = "templates_made"
