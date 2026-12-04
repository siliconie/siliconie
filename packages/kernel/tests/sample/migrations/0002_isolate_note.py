from django.db import migrations

from siliconie.kernel.isolation import EnableIsolation


class Migration(migrations.Migration):
    dependencies = [("sample", "0001_initial")]
    operations = [EnableIsolation("note")]
