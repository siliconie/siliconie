from django.db import models

from siliconie.kernel import new_id


class Site(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=40, blank=True, default="")
    address = models.CharField(max_length=300, blank=True, default="")
    project_id = models.UUIDField(null=True, blank=True)
    manager_id = models.UUIDField(null=True, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "sitelogs_site"


class Log(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    site_id = models.UUIDField()
    day = models.DateField()
    status = models.CharField(max_length=14, default="draft", db_index=True)
    weather = models.JSONField(default=dict)
    workforce = models.JSONField(default=list)
    equipment = models.JSONField(default=list)
    work = models.JSONField(default=list)
    deliveries = models.JSONField(default=list)
    visitors = models.JSONField(default=list)
    delays = models.JSONField(default=list)
    notes = models.TextField(blank=True, default="")
    photos = models.JSONField(default=list)
    written_by = models.UUIDField(null=True, blank=True)
    signed_by = models.UUIDField(null=True, blank=True)
    signed_at = models.DateTimeField(null=True, blank=True)
    countersigned_by = models.UUIDField(null=True, blank=True)
    countersigned_at = models.DateTimeField(null=True, blank=True)
    returned = models.CharField(max_length=500, blank=True, default="")
    remarks = models.JSONField(default=list)

    class Meta:
        db_table = "sitelogs_log"
        constraints = [models.UniqueConstraint(fields=["site_id", "day"], name="sitelogs_one_a_day")]
