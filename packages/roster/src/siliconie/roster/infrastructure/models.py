from django.db import models

from siliconie.kernel import new_id


class Crew(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    person = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=30, blank=True)
    skills = models.JSONField(default=list)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "roster_crew"
        constraints = [models.UniqueConstraint(fields=["container_id", "person"], name="roster_crew_once")]


class Shift(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    crew = models.ForeignKey(Crew, on_delete=models.CASCADE, related_name="shifts")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    asset_id = models.UUIDField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "roster_shift"
        indexes = [models.Index(fields=["container_id", "starts_at"], name="roster_shift_place")]
