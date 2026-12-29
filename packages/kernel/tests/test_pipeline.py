from django.conf import settings
from django.test import override_settings

from siliconie.kernel import (ANONYMOUS, ConfigurationError, Conflict, Forbidden, Invalid, Limited, NotFound,
                              Unauthenticated, deliver, registry)
from siliconie.kernel.context import bind
from siliconie.kernel.models import AuditRecord, OutboxEvent
from siliconie.kernel.testing import KernelTestCase, RefuseAuthorizer

from sample.models import Note, Seen


class Pipeline(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.org = self.directory.add("organisation")
        self.token, self.actor = self.auth.issue()
        for p in ("sample.note.create", "sample.note.read", "sample.note.delete"):
            self.grants.grant(self.actor, p, self.org)

    def create(self, title="Hi", **kw):
        return self.call("sample.note.create", {"title": title, **kw}, token=self.token, container=self.org)

    def test_a_command_runs_and_is_recorded(self):
        out = self.create("First").data
        self.assertEqual(out["title"], "First")
        entry = AuditRecord.objects.get(operation="sample.note.create")
        self.assertEqual((entry.outcome, entry.actor_id, entry.container_id, entry.decided_by),
                         ("ok", self.actor.id, self.org.id, "grants"))
        event = OutboxEvent.objects.get(name="sample.note.created")
        self.assertEqual(event.payload["title"], "First")
        self.assertEqual(deliver(), 1)
        self.assertTrue(Seen.objects.filter(title="First").exists())
        self.assertEqual(deliver(), 0)

    def test_no_actor_is_refused_and_audited(self):
        with self.assertRaises(Unauthenticated):
            self.call("sample.note.create", {"title": "x"}, container=self.org)
        entry = AuditRecord.objects.get(operation="sample.note.create")
        self.assertEqual((entry.outcome, entry.code), ("refused", "unauthenticated"))

    def test_unknown_operation(self):
        with self.assertRaises(NotFound):
            self.call("sample.nothing", token=self.token, container=self.org)

    def test_container_is_required_and_must_exist(self):
        with self.assertRaises(Invalid):
            self.call("sample.note.list", token=self.token)
        with self.assertRaises(NotFound):
            self.call("sample.note.list", token=self.token, container="7b0a2e8c-0000-7000-8000-000000000000")
        closed = self.directory.add(active=False)
        self.grants.grant(self.actor, "sample.note.read", closed)
        with self.assertRaises(NotFound):
            self.call("sample.note.list", token=self.token, container=closed)

    def test_permission_is_needed(self):
        other_token, _ = self.auth.issue()
        with self.assertRaises(Forbidden):
            self.call("sample.note.create", {"title": "x"}, token=other_token, container=self.org)
        self.assertEqual(AuditRecord.objects.get().decided_by, "none")

    def test_any_refusal_wins(self):
        with registry.use("kernel.authorizer", self.grants, RefuseAuthorizer("sample.note.create")):
            with self.assertRaises(Forbidden):
                self.create()
        self.assertEqual(AuditRecord.objects.get().decided_by, "refuse")

    def test_data_stays_in_its_container(self):
        self.create("Mine")
        other = self.directory.add()
        self.grants.grant(self.actor, "sample.note.read", other)
        self.assertEqual(len(self.call("sample.note.list", token=self.token, container=self.org).data["items"]), 1)
        self.assertEqual(self.call("sample.note.list", token=self.token, container=other).data["items"], [])

    def test_a_record_cannot_be_reached_from_another_container(self):
        note_id = self.create("Mine").data["id"]
        other = self.directory.add()
        self.grants.grant(self.actor, "sample.note.delete", other)
        with self.assertRaises(Note.DoesNotExist):
            self.call("sample.note.delete", {"id": note_id}, token=self.token, container=other)

    def test_scoped_models_refuse_without_a_context(self):
        with self.assertRaises(RuntimeError):
            list(Note.objects.all())

    def test_a_refused_handler_rolls_back(self):
        with self.assertRaises(Conflict):
            self.create("Doomed", fail=True)
        self.assertFalse(OutboxEvent.objects.exists())
        self.assertEqual(self.call("sample.note.list", token=self.token, container=self.org).data["items"], [])
        self.assertEqual(AuditRecord.objects.get().code, "sample_failure")

    def test_idempotency_key_replays_the_first_response(self):
        first = self.call("sample.note.create", {"title": "Once"}, token=self.token, container=self.org, key="k1")
        again = self.call("sample.note.create", {"title": "Once"}, token=self.token, container=self.org, key="k1")
        self.assertTrue(again.replayed)
        self.assertEqual(first.data, again.data)
        self.assertEqual(len(self.call("sample.note.list", token=self.token, container=self.org).data["items"]), 1)
        with self.assertRaises(Conflict):
            self.call("sample.note.create", {"title": "Other"}, token=self.token, container=self.org, key="k1")

    def test_anonymous_operation_and_rate_limit(self):
        self.grants.grant(ANONYMOUS, "sample.ping", self.org)
        for _ in range(3):
            out = self.call("sample.ping", container=self.org, address="10.0.0.1").data
            self.assertEqual(out, {"pong": True, "actor": "anonymous", "audience": "", "address": "10.0.0.1",
                                   "user_agent": ""})
        with self.assertRaises(Limited):
            self.call("sample.ping", container=self.org, address="10.0.0.1")
        self.call("sample.ping", container=self.org, address="10.0.0.2")

    def test_whoever_runs_the_server_may_replace_a_limit(self):
        self.grants.grant(ANONYMOUS, "sample.ping", self.org)
        more = {"rate_limits": {"sample.ping": [{"count": 5, "seconds": 60, "per": "address"}]}}
        with override_settings(SILICONIE={**settings.SILICONIE, **more}):
            for _ in range(5):
                self.call("sample.ping", container=self.org, address="10.0.0.1")
            with self.assertRaises(Limited):
                self.call("sample.ping", container=self.org, address="10.0.0.1")
        for wrong in ([], [{"count": 0, "seconds": 60}], [{"count": 5}], [{"count": 5, "seconds": 60, "per": "x"}]):
            with override_settings(SILICONIE={**settings.SILICONIE, "rate_limits": {"sample.ping": wrong}}):
                with self.assertRaises(ConfigurationError):
                    self.call("sample.ping", container=self.org, address="10.0.0.9")

    def test_the_context_knows_the_caller(self):
        from siliconie.kernel import Credentials, Request, execute

        self.grants.grant(ANONYMOUS, "sample.ping", self.org)
        out = execute(Request(operation="sample.ping", container=self.org.id,
                              credentials=Credentials({"user-agent": "Browser/1.0 " + "x" * 400}, "10.0.0.9"))).data
        self.assertEqual((out["address"], len(out["user_agent"])), ("10.0.0.9", 300))
        self.assertTrue(out["user_agent"].startswith("Browser/1.0"))

    def test_a_failed_handler_is_audited(self):
        with self.assertRaises(Invalid):
            self.call("sample.note.create", {"title": 5}, token=self.token, container=self.org)
        self.assertEqual(AuditRecord.objects.get().code, "invalid")

    def test_handlers_see_the_context(self):
        self.create("x")
        with bind(self._ctx()):
            self.assertEqual(Note.objects.get().container_id, self.org.id)

    def _ctx(self):
        from django.utils import timezone

        from siliconie.kernel import Context, new_id

        return Context(actor=self.actor, container=self.org, request_id=new_id(), now=timezone.now())
