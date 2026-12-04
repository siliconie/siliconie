from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sample", "0002_isolate_note"),
    ]

    operations = [
        migrations.AddField(model_name="note", name="deleted_at",
                            field=models.DateTimeField(blank=True, db_index=True, editable=False, null=True)),
        migrations.AddField(model_name="note", name="created_by", field=models.UUIDField(null=True)),
    ]
