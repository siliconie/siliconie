"""Form's tables. Every row belongs to one container: the database only shows a container its own forms."""
from django.db import models

from siliconie.kernel.data import ContainerModel


class Form(ContainerModel):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    status = models.CharField(max_length=20, default="draft")
    sections = models.JSONField(default=list, blank=True)
    questions = models.JSONField(default=list, blank=True)
    revision = models.PositiveIntegerField(default=0)
    version = models.PositiveIntegerField(default=0)
    audience = models.CharField(max_length=20, default="signed_in")
    one_per_person = models.BooleanField(default=False)
    editable = models.BooleanField(default=False)
    closes_at = models.DateTimeField(null=True, blank=True)
    max_responses = models.PositiveIntegerField(null=True, blank=True)
    confirmation = models.TextField(blank=True, default="")
    responses = models.PositiveIntegerField(default=0)
    created_by = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "form_form"
        indexes = [models.Index(fields=["container_id", "status"], name="form_form_status")]


class Version(ContainerModel):
    form_id = models.UUIDField()
    number = models.PositiveIntegerField()
    sections = models.JSONField(default=list, blank=True)
    questions = models.JSONField(default=list, blank=True)
    published_by = models.UUIDField(null=True, blank=True)
    published_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "form_version"
        constraints = [models.UniqueConstraint(fields=["form_id", "number"], name="form_one_version_number")]


class Response(ContainerModel):
    form_id = models.UUIDField()
    version = models.PositiveIntegerField()
    respondent_id = models.UUIDField(null=True, blank=True, db_index=True)
    answers = models.JSONField(default=dict, blank=True)
    submitted_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)
    payment_status = models.CharField(max_length=10, blank=True, default="")
    payment_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "form_response"
        indexes = [models.Index(fields=["form_id", "version"], name="form_response_version"),
                   models.Index(fields=["form_id", "respondent_id"], name="form_response_person")]
