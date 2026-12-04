from django.db import DatabaseError, connection, transaction

from siliconie.kernel import registry
from siliconie.kernel.audit import UNSCOPED_CHAIN
from siliconie.kernel.models import AuditRecord
from siliconie.kernel import testing
from siliconie.kernel.testing import KernelTestCase


class Audit(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.org = self.directory.add()
        self.token, self.actor = self.auth.issue()
        self.grants.grant(self.actor, "sample.note.create", self.org)
        self.sink = registry.one("kernel.audit_sink")

    def make_entries(self, n=3):
        for i in range(n):
            self.call("sample.note.create", {"title": f"n{i}"}, token=self.token, container=self.org)

    def test_entries_form_a_chain_per_boundary(self):
        self.make_entries()
        seqs = list(AuditRecord.objects.filter(chain=self.org.boundary).order_by("seq").values_list("seq", flat=True))
        self.assertEqual(seqs, [1, 2, 3])
        self.assertTrue(self.sink.verify(self.org.boundary))

    def test_refusals_without_a_container_use_the_unscoped_chain(self):
        from siliconie.kernel import Invalid

        with self.assertRaises(Invalid):
            self.call("sample.note.create", {"title": "x"}, token=self.token)
        self.assertEqual(AuditRecord.objects.get().chain, UNSCOPED_CHAIN)

    def test_the_database_refuses_changes(self):
        self.make_entries(1)
        for sql in ("UPDATE siliconie_audit SET outcome = 'ok'", "DELETE FROM siliconie_audit"):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError):
                with transaction.atomic(), connection.cursor() as cursor:
                    cursor.execute(sql)

    def test_the_model_refuses_changes(self):
        self.make_entries(1)
        entry = AuditRecord.objects.get()
        with self.assertRaises(PermissionError):
            entry.save()
        with self.assertRaises(PermissionError):
            entry.delete()

    def test_tampering_is_detected(self):
        self.make_entries(3)
        with connection.cursor() as cursor:
            cursor.execute("ALTER TABLE siliconie_audit DISABLE TRIGGER siliconie_audit_append_only")
            cursor.execute("UPDATE siliconie_audit SET operation = 'sample.forged' WHERE seq = 2")
            cursor.execute("ALTER TABLE siliconie_audit ENABLE TRIGGER siliconie_audit_append_only")
        self.assertFalse(self.sink.verify(self.org.boundary))


class KernelAttacks(testing.AttackTests):
    """Generated attacks against every installed operation: the kernel's own and the sample package's."""
