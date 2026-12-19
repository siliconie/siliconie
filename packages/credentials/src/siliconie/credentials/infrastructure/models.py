from django.db import models

from siliconie.kernel import new_id


class Kind(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=200)
    about = models.CharField(max_length=10)
    guide = models.TextField(blank=True, default="")
    needs_expiry = models.BooleanField(default=True)
    needs_number = models.BooleanField(default=False)
    needs_file = models.BooleanField(default=False)
    remind_days = models.JSONField(default=list)
    retired = models.BooleanField(default=False)

    class Meta:
        db_table = "credentials_kind"


class Record(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField()
    title = models.CharField(max_length=200)
    kind = models.ForeignKey(Kind, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    person_id = models.UUIDField(null=True, blank=True, db_index=True)
    own = models.BooleanField(default=False)
    issuer = models.CharField(max_length=200, blank=True, default="")
    number = models.CharField(max_length=100, blank=True, default="")
    starts_on = models.DateField(null=True, blank=True)
    expires_on = models.DateField(null=True, blank=True)
    file_id = models.UUIDField(null=True, blank=True, unique=True)
    note = models.TextField(blank=True, default="")
    keeper_id = models.UUIDField(null=True, blank=True)
    replaces = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    status = models.CharField(max_length=10)
    reason = models.CharField(max_length=1000, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "credentials_record"
        indexes = [models.Index(fields=["container_id", "own", "id"], name="credentials_record_place"),
                   models.Index(fields=["container_id", "expires_on"], name="credentials_record_expiry")]


class Share(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    record = models.ForeignKey(Record, on_delete=models.CASCADE, related_name="+")
    container_id = models.UUIDField()
    owner = models.CharField(max_length=100, blank=True, default="")
    subject_id = models.CharField(max_length=100, blank=True, default="")
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "credentials_share"
        constraints = [models.UniqueConstraint(fields=["record", "container_id", "owner", "subject_id"],
                                               condition=models.Q(ended_at=None), name="credentials_share_once")]
        indexes = [models.Index(fields=["container_id", "owner", "subject_id"], name="credentials_share_given")]


class Check(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    record = models.ForeignKey(Record, on_delete=models.CASCADE, related_name="+")
    container_id = models.UUIDField()
    person_id = models.UUIDField(db_index=True)
    passed = models.BooleanField()
    note = models.CharField(max_length=1000, blank=True, default="")
    at = models.DateTimeField()

    class Meta:
        db_table = "credentials_check"
