from django.db import models

from siliconie.kernel import new_id


class Document(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    kind = models.CharField(max_length=80)
    number = models.CharField(max_length=30)
    subject_type = models.CharField(max_length=80, blank=True)
    subject_id = models.CharField(max_length=80, blank=True)
    title = models.CharField(max_length=200, blank=True)
    data = models.JSONField(default=dict)
    files = models.JSONField(default=list)
    issued_by = models.UUIDField(null=True, blank=True)
    issued_at = models.DateTimeField()
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "documents_document"
        constraints = [models.UniqueConstraint(fields=["container_id", "number"], name="documents_number_once")]
        indexes = [models.Index(fields=["subject_type", "subject_id"], name="documents_subject"),
                   models.Index(fields=["container_id", "kind", "-id"], name="documents_place")]


class Sequence(models.Model):
    container_id = models.UUIDField()
    prefix = models.CharField(max_length=8)
    year = models.IntegerField()
    last = models.IntegerField(default=0)

    class Meta:
        db_table = "documents_sequence"
        constraints = [models.UniqueConstraint(fields=["container_id", "prefix", "year"],
                                               name="documents_sequence_once")]
