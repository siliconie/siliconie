from django.db import models

from siliconie.kernel import new_id


class Recipe(models.Model):
    id = models.UUIDField(primary_key=True, default=new_id, editable=False)
    container_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=160)
    category = models.CharField(max_length=60, blank=True, default="")
    portions = models.PositiveIntegerField(default=1)
    price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    description = models.CharField(max_length=1000, blank=True, default="")
    method = models.TextField(blank=True, default="")
    lines = models.JSONField(default=list, blank=True)
    allergens = models.JSONField(default=list, blank=True)
    prep_minutes = models.PositiveIntegerField(null=True, blank=True)
    on_menu = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    sort_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "recipes_recipe"
