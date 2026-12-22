# Payments waiting the longest, found without reading every payment: for the staff report.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('siliconie_payments', '0004_next_url'),
    ]

    operations = [
        migrations.AddIndex(
            model_name='payment',
            index=models.Index(fields=['status', 'created_at'], name='payments_status_made'),
        ),
    ]
