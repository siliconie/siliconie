"""Shipment steps move to tracking, as milestones of ``logistics.shipment`` that belong to the shop that sent
it. They keep their ids, so running this twice copies nothing twice. Then logistics' own table goes."""
from django.db import migrations

COPY = """
INSERT INTO tracking_milestone (id, subject_type, subject_id, container_id, code, note, by, at, lat, lng)
SELECT st.id, 'logistics.shipment', st.shipment_id::text, sh.shipper_id, st.status, st.note, st.by,
       COALESCE(st.at, sh.created_at, now()), st.lat, st.lng
FROM logistics_step st JOIN logistics_shipment sh ON sh.id = st.shipment_id
ON CONFLICT (id) DO NOTHING
"""


def to_tracking(apps, schema_editor):
    if "logistics_step" in schema_editor.connection.introspection.table_names():
        with schema_editor.connection.cursor() as cursor:
            cursor.execute(COPY)


class Migration(migrations.Migration):
    dependencies = [
        ("siliconie_logistics", "0001_initial"),
        ("siliconie_tracking", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(to_tracking, migrations.RunPython.noop),
        migrations.DeleteModel(name="Step"),
    ]
