"""Personal settings: an actor's own value of a setting, for one container or the whole platform."""
import siliconie.kernel.ids

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("siliconie_kernel", "0005_audit_audience"),
    ]

    operations = [
        migrations.CreateModel(
            name="ActorSettingValue",
            fields=[
                ("id", models.UUIDField(default=siliconie.kernel.ids.new_id, editable=False, primary_key=True, serialize=False)),
                ("actor_id", models.UUIDField()),
                ("container_id", models.UUIDField()),
                ("key", models.CharField(max_length=200)),
                ("value", models.JSONField(null=True)),
                ("updated_at", models.DateTimeField()),
            ],
            options={"db_table": "siliconie_actor_setting"},
        ),
        migrations.AddConstraint(
            model_name="actorsettingvalue",
            constraint=models.UniqueConstraint(fields=("actor_id", "container_id", "key"),
                                               name="siliconie_actor_setting_once"),
        ),
        migrations.AddIndex(
            model_name="actorsettingvalue",
            index=models.Index(fields=["actor_id", "key"], name="siliconie_actor_setting_key"),
        ),
    ]
