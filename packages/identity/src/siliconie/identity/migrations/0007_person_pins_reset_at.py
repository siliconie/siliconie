"""When staff last asked a person's apps to forget their PINs."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("siliconie_identity", "0006_service_accounts_moved"),
    ]

    operations = [
        migrations.AddField(model_name="person", name="pins_reset_at", field=models.DateTimeField(null=True)),
    ]
