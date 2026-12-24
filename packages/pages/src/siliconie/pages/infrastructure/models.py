from django.db import models

from siliconie.kernel import new_id


class Site(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(unique=True)
    repository_id = models.UUIDField()
    title = models.CharField(max_length=200)
    tagline = models.CharField(max_length=300, blank=True, default="")
    status = models.CharField(max_length=10)
    home_id = models.UUIDField(null=True, blank=True)
    published_revision = models.UUIDField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "pages_site"
