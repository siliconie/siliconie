from siliconie.kernel import Conflict, Forbidden, jobs
from siliconie.kernel.models import Job
from siliconie.kernel.testing import KernelTestCase


class Records(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.platform = self.directory.add("platform")
        self.org = self.directory.add("organisation", parent=self.platform)
        self.other = self.directory.add("organisation", parent=self.platform)
        self.token, self.actor = self.auth.issue()
        self.staff, self.staff_actor = self.auth.issue()
        for c in (self.org, self.other):
            self.grants.grant(self.actor, "sample.note.create", c)
        self.grants.grant(self.actor, "kernel.audit.read", self.org)
        for p in ("kernel.audit.read", "kernel.events.read", "kernel.jobs.read", "kernel.jobs.manage"):
            self.grants.grant(self.staff_actor, p, self.platform)

    def note(self, container, title="n"):
        self.call("sample.note.create", {"title": title}, token=self.token, container=container)

    def staff_call(self, operation, data=None):
        return self.call(operation, data or {}, token=self.staff, container=self.platform).data

    def test_platform_staff_see_every_container_newest_first(self):
        self.note(self.org, "a")
        self.note(self.other, "b")
        items = self.staff_call("kernel.audit.list", {"operation": "sample."})["items"]
        self.assertEqual([i["container"] for i in items], [str(self.other.id), str(self.org.id)])
        only = self.staff_call("kernel.audit.list", {"container": str(self.org.id), "operation": "sample."})
        self.assertEqual(len(only["items"]), 1)
        self.assertEqual(only["items"][0]["outcome"], "ok")

    def test_managers_see_only_their_own_container(self):
        self.note(self.org)
        self.note(self.other)
        data = self.call("kernel.audit.list", {"container": str(self.other.id), "operation": "sample."},
                         token=self.token, container=self.org).data
        self.assertEqual({i["container"] for i in data["items"]}, {str(self.org.id)})

    def test_pages_walk_back_in_time(self):
        for i in range(3):
            self.note(self.org, f"n{i}")
        first = self.staff_call("kernel.audit.list", {"operation": "sample.", "limit": 2})
        rest = self.staff_call("kernel.audit.list", {"operation": "sample.", "limit": 2, "cursor": first["next"]})
        self.assertEqual(len(first["items"]) + len(rest["items"]), 3)
        self.assertIsNone(rest["next"])
        self.assertGreater(first["items"][1]["id"], rest["items"][0]["id"])

    def test_events_show_their_listeners(self):
        self.note(self.org)
        items = self.staff_call("kernel.events.list", {"name": "sample.note"})["items"]
        self.assertEqual(items[0]["name"], "sample.note.created")
        self.assertIn("deliveries", items[0])

    def test_events_and_jobs_are_for_platform_staff_only(self):
        with self.assertRaises(Forbidden):
            self.call("kernel.events.list", {}, token=self.token, container=self.org)

    def test_a_waiting_job_can_be_cancelled_and_a_dead_one_run_again(self):
        job = jobs.schedule("sample.note.create", {"title": "Later"}, container=self.org.id)
        listed = self.staff_call("kernel.jobs.list", {"status": "queued"})["items"]
        self.assertEqual(listed[0]["id"], str(job))
        self.assertEqual(self.staff_call("kernel.jobs.cancel", {"id": str(job)})["status"], "cancelled")
        with self.assertRaises(Conflict):
            self.staff_call("kernel.jobs.cancel", {"id": str(job)})
        Job.objects.filter(id=job).update(status="dead", attempts=5, last_error="boom")
        again = self.staff_call("kernel.jobs.retry", {"id": str(job)})
        self.assertEqual((again["status"], again["attempts"], again["last_error"]), ("queued", 0, ""))


class SystemEvents(KernelTestCase):
    def test_an_event_made_by_maintenance_code_reaches_its_listeners(self):
        from siliconie.kernel import new_id
        from siliconie.kernel.events import deliver, publish
        from siliconie.kernel.isolation import system_context
        from siliconie.kernel.models import OutboxEvent

        from sample.manifest import NoteCreated
        from sample.models import Seen

        with system_context() as ctx:
            publish(ctx, NoteCreated(note=new_id(), title="Installed"))
        deliver()
        self.assertTrue(OutboxEvent.objects.get().completed_at)
        with system_context():
            self.assertTrue(Seen.objects.filter(title="Installed").exists())
