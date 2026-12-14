"""Service accounts and their API keys moved to the service package, whose migration 0001 copies them first.
Refuses to drop them where there are some and the service package is not installed."""
from django.apps import apps as django_apps
from django.db import migrations


def check_moved(apps, schema_editor):
    if django_apps.is_installed("siliconie.service"):
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM identity_service_account")
        if cursor.fetchone()[0]:
            raise RuntimeError("identity's service accounts now live in the service package: add "
                               "'siliconie.service' to INSTALLED_APPS and migrate again, or they would be lost")


class Migration(migrations.Migration):

    dependencies = [
        ("siliconie_identity", "0005_onto_the_actor_base"),
    ]

    operations = [
        migrations.RunPython(check_moved, migrations.RunPython.noop),
        migrations.DeleteModel(name="ApiKey"),
        migrations.DeleteModel(name="ServiceAccount"),
    ]
