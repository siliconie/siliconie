# Ways a person chose to keep for paying next time, only when they ask.

from django.db import migrations, models

import siliconie.kernel.ids


class Migration(migrations.Migration):

    dependencies = [
        ('siliconie_payments', '0005_status_index'),
    ]

    operations = [
        migrations.CreateModel(
            name='SavedMethod',
            fields=[
                ('id', models.UUIDField(default=siliconie.kernel.ids.new_id, editable=False, primary_key=True,
                                        serialize=False)),
                ('person_id', models.UUIDField(db_index=True)),
                ('kind', models.CharField(max_length=20)),
                ('account', models.CharField(max_length=120)),
                ('network', models.CharField(blank=True, default='', max_length=40)),
                ('provider', models.CharField(blank=True, default='', max_length=60)),
                ('token', models.CharField(blank=True, default='', max_length=255)),
                ('label', models.CharField(blank=True, default='', max_length=80)),
                ('preferred', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField()),
                ('used_at', models.DateTimeField(blank=True, null=True)),
            ],
            options={'db_table': 'payments_saved_method'},
        ),
        migrations.AddConstraint(
            model_name='savedmethod',
            constraint=models.UniqueConstraint(fields=('person_id', 'kind', 'account'),
                                               name='payments_saved_method_one'),
        ),
    ]
