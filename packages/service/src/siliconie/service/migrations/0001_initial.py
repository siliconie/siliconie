"""Service accounts and API keys, moved from identity with their ids: keys made before the move keep working."""
import django.db.models.deletion
import siliconie.kernel.ids
from django.db import migrations, models

ACCOUNT = "id, container_id, name, created_by, created_at, disabled_at"
KEY = "id, prefix, key_hash, label, created_by, created_at, expires_at, revoked_at, last_used_at, scopes"


def _copy(schema_editor, source: str, target: str, columns: str, source_columns: str | None = None) -> None:
    if source not in schema_editor.connection.introspection.table_names():
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(f"INSERT INTO {target} ({columns}) SELECT {source_columns or columns} FROM {source} "
                       f"ON CONFLICT (id) DO NOTHING")


def from_identity(apps, schema_editor):
    _copy(schema_editor, "identity_service_account", "service_account", ACCOUNT)
    _copy(schema_editor, "identity_api_key", "service_key", f"account_id, {KEY}", f"service_account_id, {KEY}")


def to_identity(apps, schema_editor):
    _copy(schema_editor, "service_account", "identity_service_account", ACCOUNT)
    _copy(schema_editor, "service_key", "identity_api_key", f"service_account_id, {KEY}", f"account_id, {KEY}")


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("siliconie_identity", "0005_onto_the_actor_base"),
    ]
    run_before = [
        ("siliconie_identity", "0006_service_accounts_moved"),
    ]

    operations = [
        migrations.CreateModel(
            name="Account",
            fields=[
                ("id", models.UUIDField(default=siliconie.kernel.ids.new_id, editable=False, primary_key=True,
                                        serialize=False)),
                ("container_id", models.UUIDField(db_index=True)),
                ("name", models.CharField(max_length=200)),
                ("created_by", models.UUIDField(null=True)),
                ("created_at", models.DateTimeField()),
                ("disabled_at", models.DateTimeField(null=True)),
            ],
            options={"db_table": "service_account"},
        ),
        migrations.CreateModel(
            name="Key",
            fields=[
                ("id", models.UUIDField(default=siliconie.kernel.ids.new_id, editable=False, primary_key=True,
                                        serialize=False)),
                ("prefix", models.CharField(max_length=20)),
                ("key_hash", models.CharField(max_length=64, unique=True)),
                ("label", models.CharField(blank=True, max_length=200)),
                ("created_by", models.UUIDField(null=True)),
                ("created_at", models.DateTimeField()),
                ("expires_at", models.DateTimeField()),
                ("revoked_at", models.DateTimeField(null=True)),
                ("last_used_at", models.DateTimeField(null=True)),
                ("scopes", models.JSONField(default=list)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="keys",
                                              to="siliconie_service.account")),
            ],
            options={"db_table": "service_key"},
        ),
        migrations.RunPython(from_identity, to_identity),
    ]
