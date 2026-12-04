import io
import json
from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone

from siliconie.kernel import SYSTEM
from siliconie.kernel.data import purge_deleted
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import AuditRecord, OutboxEvent
from siliconie.kernel.testing import KernelTestCase

from sample.models import Note


class SoftDelete(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.org = self.directory.add()
        self.token, self.actor = self.auth.issue()
        for p in ("sample.note.create", "sample.note.read", "sample.note.delete", "kernel.settings.change"):
            self.grants.grant(self.actor, p, self.org)

    def create(self, title="n"):
        return self.call("sample.note.create", {"title": title}, token=self.token, container=self.org).data["id"]

    def listed(self):
        return [n["title"] for n in self.call("sample.note.list", token=self.token, container=self.org).data["items"]]

    def all_notes(self):
        with system_context():
            return list(Note.across.order_by("title").values_list("title", "deleted_at"))

    def test_deleting_hides_the_record_but_keeps_it(self):
        note = self.create("gone")
        self.create("kept")
        self.call("sample.note.delete", {"id": note}, token=self.token, container=self.org)
        self.assertEqual(self.listed(), ["kept"])
        self.assertIsNotNone(dict(self.all_notes())["gone"])

    def test_a_deleted_record_can_be_restored(self):
        note = self.create("back")
        self.call("sample.note.delete", {"id": note}, token=self.token, container=self.org)
        with system_context(self.org.id):
            Note.with_deleted.get(id=note).restore()
        self.assertEqual(self.listed(), ["back"])

    def test_purging_waits_for_the_containers_retention(self):
        old, recent = self.create("old"), self.create("recent")
        for n in (old, recent):
            self.call("sample.note.delete", {"id": n}, token=self.token, container=self.org)
        with system_context():
            Note.across.filter(id=old).update(deleted_at=timezone.now() - timedelta(days=31))
        self.assertEqual(purge_deleted(), 1)
        self.assertEqual([t for t, _ in self.all_notes()], ["recent"])

        self.call("kernel.settings.set", {"key": "kernel.deleted_retention", "value": "1d"},
                  token=self.token, container=self.org)
        self.assertEqual(purge_deleted(now=timezone.now() + timedelta(days=2)), 1)
        self.assertEqual(self.all_notes(), [])

    def test_the_purge_command_reports(self):
        out = io.StringIO()
        call_command("siliconie_purge", stdout=out)
        self.assertEqual(out.getvalue().strip(), "purged 0 records")


class PersonalDataRequests(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.org = self.directory.add()
        self.token, self.actor = self.auth.issue()
        self.other_token, self.other = self.auth.issue()
        for actor in (self.actor, self.other):
            for p in ("sample.note.create", "sample.note.delete"):
                self.grants.grant(actor, p, self.org)
        self.grants.grant(self.actor, "kernel.personal_data.export", self.org)
        self.grants.grant(self.actor, "kernel.personal_data.erase", self.org)

    def test_export_gathers_what_every_package_holds(self):
        mine = self.call("sample.note.create", {"title": "mine"}, token=self.token, container=self.org).data["id"]
        self.call("sample.note.create", {"title": "theirs"}, token=self.other_token, container=self.org)
        self.call("sample.note.delete", {"id": mine}, token=self.token, container=self.org)
        got = self.call("kernel.personal_data.export", {"id": str(self.actor.id)}, token=self.token,
                        container=self.org).data
        self.assertEqual(got["data"]["sample.notes"], [{"id": mine, "title": "mine", "deleted": True}])

    def test_erase_removes_for_good_and_is_recorded(self):
        self.call("sample.note.create", {"title": "mine"}, token=self.token, container=self.org)
        self.call("sample.note.create", {"title": "theirs"}, token=self.other_token, container=self.org)
        got = self.call("kernel.personal_data.erase", {"id": str(self.actor.id)}, token=self.token,
                        container=self.org).data
        self.assertEqual(got, {"erased": {"sample.notes": 1}})
        with system_context():
            self.assertEqual(list(Note.across.values_list("title", flat=True)), ["theirs"])
        entry = AuditRecord.objects.filter(operation="kernel.personal_data.erase").get()
        self.assertEqual((entry.outcome, entry.resource_id), ("ok", str(self.actor.id)))
        self.assertTrue(OutboxEvent.objects.filter(name="kernel.personal_data.erased").exists())

    def test_the_command_runs_as_the_system(self):
        self.grants.grant(SYSTEM, "kernel.personal_data.export", self.org)
        self.call("sample.note.create", {"title": "mine"}, token=self.token, container=self.org)
        out = io.StringIO()
        call_command("siliconie_personal_data", "export", container=str(self.org.id), person=str(self.actor.id),
                     stdout=out)
        self.assertEqual([n["title"] for n in json.loads(out.getvalue())["data"]["sample.notes"]], ["mine"])
