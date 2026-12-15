"""Drivers move to roster (crew with the skill ``driver`` and their mode), vehicles to assets, and delivery zones to
pricing (rates for ``logistics.delivery``). They keep their ids, so shipments still point at the same driver and
vehicle, and running this twice copies nothing twice. Then logistics' own tables go."""
from django.db import migrations

DRIVERS = """
INSERT INTO roster_crew (id, container_id, person, name, phone, skills, active, created_at, updated_at)
SELECT id, container_id, person, name, phone,
       (SELECT jsonb_agg(s ORDER BY s) FROM unnest(ARRAY['driver', mode]) s), active,
       COALESCE(created_at, now()), now()
FROM logistics_driver
ON CONFLICT DO NOTHING
"""
VEHICLES = """
INSERT INTO assets_asset (id, container_id, kind, name, identifier, mode, capacity_kg, status, notes, created_at,
                          updated_at)
SELECT id, container_id,
       CASE mode WHEN 'air' THEN 'assets.aircraft' WHEN 'sea' THEN 'assets.vessel'
                 WHEN 'inland_water' THEN 'assets.vessel' ELSE 'assets.vehicle' END,
       COALESCE(NULLIF(plate, ''), initcap(replace(mode, '_', ' '))), plate, mode, capacity_kg,
       CASE WHEN active THEN 'available' ELSE 'retired' END, '', now(), now()
FROM logistics_vehicle
ON CONFLICT DO NOTHING
"""
ZONES = """
INSERT INTO pricing_rate (id, container_id, service, name, area, currency, base, per_kg, per_km, minimum, free_over,
                          surcharges, eta_days, active, updated_at)
SELECT id, container_id, 'logistics.delivery', name, jsonb_build_object('regions', regions, 'districts', districts),
       currency, fee, per_kg, 0, 0, free_over, '[]'::jsonb, eta_days, active, now()
FROM logistics_zone
ON CONFLICT DO NOTHING
"""


def move(apps, schema_editor):
    tables = set(schema_editor.connection.introspection.table_names())
    with schema_editor.connection.cursor() as cursor:
        for table, sql in (("logistics_driver", DRIVERS), ("logistics_vehicle", VEHICLES), ("logistics_zone", ZONES)):
            if table in tables:
                cursor.execute(sql)


class Migration(migrations.Migration):
    dependencies = [
        ("siliconie_logistics", "0002_steps_to_tracking"),
        ("siliconie_roster", "0001_initial"),
        ("siliconie_assets", "0001_initial"),
        ("siliconie_pricing", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(move, migrations.RunPython.noop),
        migrations.DeleteModel(name="Driver"),
        migrations.DeleteModel(name="Vehicle"),
        migrations.DeleteModel(name="Zone"),
    ]
