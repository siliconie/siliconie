from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('siliconie_marking', '0002_schemes_pages_proposals'),
    ]

    operations = [
        migrations.AddField(
            model_name='candidate',
            name='removed_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
