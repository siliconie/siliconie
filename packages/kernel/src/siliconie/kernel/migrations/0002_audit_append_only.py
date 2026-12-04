"""The database itself refuses to change or delete audit entries, whatever code runs."""
from django.db import migrations

FORWARD = """
CREATE FUNCTION siliconie_audit_refuse() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit entries are append-only' USING ERRCODE = 'insufficient_privilege';
END;
$$;
CREATE TRIGGER siliconie_audit_append_only
    BEFORE UPDATE OR DELETE ON siliconie_audit
    FOR EACH ROW EXECUTE FUNCTION siliconie_audit_refuse();
"""

BACKWARD = """
DROP TRIGGER IF EXISTS siliconie_audit_append_only ON siliconie_audit;
DROP FUNCTION IF EXISTS siliconie_audit_refuse();
"""


class Migration(migrations.Migration):
    dependencies = [("siliconie_kernel", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, BACKWARD)]
