from django.db import models

from siliconie.kernel import new_id


class Contact(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    kind = models.CharField(max_length=12)
    name = models.CharField(max_length=200)
    title = models.CharField(max_length=120, blank=True, default="")
    organisation_id = models.UUIDField(null=True, blank=True, db_index=True)
    emails = models.JSONField(default=list)
    phones = models.JSONField(default=list)
    address = models.CharField(max_length=500, blank=True, default="")
    website = models.CharField(max_length=310, blank=True, default="")
    tags = models.JSONField(default=list)
    owner_id = models.UUIDField(null=True, blank=True)
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    note = models.TextField(blank=True, default="")
    archived = models.BooleanField(default=False)
    merged_into_id = models.UUIDField(null=True, blank=True)
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(null=True)
    search = models.TextField(blank=True, default="")  # name, addresses and tags in lower case, for finding

    class Meta:
        db_table = "contacts_contact"
        indexes = [models.Index(fields=["container_id", "archived", "id"], name="contacts_by_place")]
