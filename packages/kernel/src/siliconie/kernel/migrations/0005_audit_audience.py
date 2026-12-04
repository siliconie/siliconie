from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("siliconie_kernel", "0004_jobs"),
    ]

    operations = [
        migrations.AddField(model_name="auditrecord", name="audience",
                            field=models.CharField(blank=True, default="", max_length=30)),
    ]
