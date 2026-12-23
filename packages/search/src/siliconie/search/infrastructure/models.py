from django.db import models

from siliconie.kernel import new_id


class Document(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    type = models.CharField(max_length=80)
    source_id = models.CharField(max_length=80)
    title = models.CharField(max_length=300)
    snippet = models.CharField(max_length=500, blank=True, default="")
    body = models.TextField(blank=True, default="")
    link = models.CharField(max_length=500, blank=True, default="")
    facts = models.JSONField(default=dict)
    permission = models.CharField(max_length=120, blank=True, default="")
    public = models.BooleanField(default=False)
    indexed_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "search_document"
        indexes = [models.Index(fields=["container_id", "type"], name="search_document_place")]
        constraints = [models.UniqueConstraint(fields=["type", "source_id"], name="search_document_once")]
