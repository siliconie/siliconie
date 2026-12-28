from datetime import timedelta

from django.utils import timezone

from siliconie.kernel import SYSTEM, ConfigurationError, jobs
from siliconie.kernel.context import bind
from siliconie.kernel.models import AuditRecord, Job
from siliconie.kernel.testing import KernelTestCase

from sample.models import Note


class Jobs(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.org = self.directory.add()
        for p in ("sample.note.create", "sample.boom"):
            self.grants.grant(SYSTEM, p, self.org)

    def notes(self):
        from siliconie.kernel import Context, new_id

        with bind(Context(actor=SYSTEM, container=self.org, request_id=new_id(), now=timezone.now())):
            return list(Note.objects.values_list("title", flat=True))

    def test_a_due_job_runs_as_the_system_actor(self):
        jobs.schedule("sample.note.create", {"title": "Later"}, container=self.org.id)
        self.assertEqual(jobs.run_due(), 1)
        self.assertEqual(self.notes(), ["Later"])
        job = Job.objects.get()
        self.assertEqual((job.status, job.result["title"]), ("done", "Later"))
        entry = AuditRecord.objects.get(operation="sample.note.create")
        self.assertEqual((entry.actor_kind, entry.channel, entry.outcome), ("system", "job", "ok"))

    def test_a_worker_can_keep_to_some_jobs_or_leave_some_to_others(self):
        jobs.schedule("sample.note.create", {"title": "Quick"}, container=self.org.id)
        jobs.schedule("sample.boom", {}, container=self.org.id, max_attempts=1)
        self.assertEqual(jobs.run_due(skip=("sample.boom",)), 1)  # the slow kind is left for another worker
        self.assertEqual(self.notes(), ["Quick"])
        self.assertEqual(Job.objects.get(operation="sample.boom").status, "queued")
        self.assertEqual(jobs.run_due(only=("sample.note",)), 0)  # nothing of that kind is left
        self.assertEqual(jobs.run_due(only=("sample.boom", "other.")), 1)
        self.assertNotEqual(Job.objects.get(operation="sample.boom").status, "queued")

    def test_a_future_job_waits(self):
        jobs.schedule("sample.note.create", {"title": "x"}, container=self.org.id,
                      at=timezone.now() + timedelta(hours=1))
        self.assertEqual(jobs.run_due(), 0)

    def test_a_refusal_stops_the_job_at_once(self):
        other = self.directory.add()  # the system actor has no grant here
        jobs.schedule("sample.note.create", {"title": "x"}, container=other.id)
        jobs.run_due()
        job = Job.objects.get()
        self.assertEqual((job.status, job.last_error, job.attempts), ("dead", "forbidden", 1))

    def test_a_failure_is_retried_then_stops(self):
        jobs.schedule("sample.boom", container=self.org.id, max_attempts=2)
        jobs.run_due()
        job = Job.objects.get()
        self.assertEqual((job.status, job.last_error), ("queued", "RuntimeError"))
        self.assertGreater(job.run_at, timezone.now())
        Job.objects.update(run_at=timezone.now())
        jobs.run_due()
        job.refresh_from_db()
        self.assertEqual((job.status, job.attempts), ("dead", 2))
        self.assertEqual(AuditRecord.objects.filter(operation="sample.boom", outcome="failed").count(), 2)

    def test_a_waiting_key_is_not_queued_twice(self):
        a = jobs.schedule("sample.note.create", {"title": "x"}, container=self.org.id, key="once")
        b = jobs.schedule("sample.note.create", {"title": "x"}, container=self.org.id, key="once")
        self.assertEqual(a, b)
        self.assertEqual(Job.objects.count(), 1)

    def test_a_repeating_job_queues_its_next_run(self):
        jobs.schedule("sample.note.create", {"title": "tick"}, container=self.org.id, every=timedelta(hours=1),
                      key="ticker")
        jobs.run_due()
        nxt = Job.objects.get(status="queued")
        self.assertGreater(nxt.run_at, timezone.now() + timedelta(minutes=59))
        self.assertEqual(nxt.key, "ticker")

    def test_a_stuck_job_is_taken_again(self):
        jobs.schedule("sample.note.create", {"title": "x"}, container=self.org.id)
        Job.objects.update(status="running", started_at=timezone.now() - timedelta(hours=1), attempts=1)
        self.assertEqual(jobs.run_due(), 1)
        self.assertEqual(Job.objects.get().status, "done")

    def test_cancel(self):
        job_id = jobs.schedule("sample.note.create", {"title": "x"}, container=self.org.id)
        self.assertTrue(jobs.registry.one("kernel.jobs").cancel(job_id))
        self.assertEqual(jobs.run_due(), 0)

    def test_unknown_operations_are_refused_when_scheduled(self):
        with self.assertRaises(ConfigurationError):
            jobs.schedule("sample.nothing", container=self.org.id)
