from contextlib import contextmanager

from django.db import DatabaseError, connection, transaction

from siliconie.kernel.isolation import check_isolation, isolated_tables, system_context
from siliconie.kernel.testing import KernelTestCase

from sample.models import Note

ROLE = "siliconie_rls_test"


class RowLevelSecurity(KernelTestCase):
    """The database itself keeps containers apart, even for raw SQL that forgets the scope."""

    def setUp(self):
        super().setUp()
        self.a, self.b = self.directory.add(), self.directory.add()
        token, actor = self.auth.issue()
        for c in (self.a, self.b):
            self.grants.grant(actor, "sample.note.create", c)
            self.call("sample.note.create", {"title": f"in {c.id}"}, token=token, container=c)
        with connection.cursor() as cursor:
            cursor.execute("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
            self.bypasses = cursor.fetchone()[0]
            if self.bypasses:  # Postgres skips policies for this role; prove them with an ordinary one
                # Undone when the test's transaction rolls back.
                cursor.execute(f"CREATE ROLE {ROLE} NOLOGIN")
                cursor.execute(f"GRANT USAGE ON SCHEMA public TO {ROLE}")
                cursor.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON sample_note TO {ROLE}")

    @contextmanager
    def as_app(self, container=None, system=False):
        """Run SQL as an ordinary role, with the settings the pipeline would set."""
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SELECT set_config('siliconie.container', %s, true), "
                           "set_config('siliconie.system', %s, true)",
                           [str(container.id) if container else "", "on" if system else "off"])
            if self.bypasses:
                cursor.execute(f"SET LOCAL ROLE {ROLE}")
            yield cursor

    def count(self, **kw):
        with self.as_app(**kw) as cursor:
            cursor.execute("SELECT count(*) FROM sample_note")
            return cursor.fetchone()[0]

    def test_nothing_is_visible_outside_an_operation(self):
        self.assertEqual(self.count(), 0)

    def test_only_the_current_containers_rows_are_visible(self):
        self.assertEqual(self.count(container=self.a), 1)
        with self.as_app(container=self.a) as cursor:
            cursor.execute("SELECT container_id FROM sample_note")
            self.assertEqual([r[0] for r in cursor.fetchall()], [self.a.id])

    def test_writing_into_another_container_is_refused(self):
        with self.assertRaises(DatabaseError):
            with self.as_app(container=self.a) as cursor:
                cursor.execute("INSERT INTO sample_note (id, container_id, title) VALUES (gen_random_uuid(), %s, 'x')",
                               [str(self.b.id)])

    def test_another_containers_rows_cannot_be_changed(self):
        with self.as_app(container=self.a) as cursor:
            cursor.execute("UPDATE sample_note SET title = 'taken' WHERE container_id = %s", [str(self.b.id)])
            self.assertEqual(cursor.rowcount, 0)
            cursor.execute("DELETE FROM sample_note WHERE container_id = %s", [str(self.b.id)])
            self.assertEqual(cursor.rowcount, 0)

    def test_the_system_actor_sees_every_container(self):
        self.assertEqual(self.count(system=True), 2)
        with system_context():
            self.assertEqual(Note.across.count(), 2)

    def test_the_check_finds_tables_without_isolation(self):
        self.assertEqual(isolated_tables()["sample_note"], (True, True, True))
        self.assertEqual([e.id for e in check_isolation(databases=["default"]) if e.id.startswith("siliconie.E")], [])
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("ALTER TABLE sample_note NO FORCE ROW LEVEL SECURITY")
            self.assertIn("siliconie.E001", [e.id for e in check_isolation(databases=["default"])])
            transaction.set_rollback(True)

    def test_a_table_not_made_yet_does_not_stop_migrate(self):
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("DROP TABLE sample_note")
            self.assertNotIn("sample_note", isolated_tables())
            self.assertEqual([e.id for e in check_isolation(databases=["default"]) if e.id.startswith("siliconie.E")],
                             [])
            transaction.set_rollback(True)
