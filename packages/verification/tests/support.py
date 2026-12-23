import io
import json
from contextlib import ExitStack
from datetime import timedelta
from uuid import UUID

from django.core.management import call_command
from django.core.serializers.json import DjangoJSONEncoder
from django.test import TestCase
from django.utils import timezone

from siliconie.kernel import ActorRef, Credentials, Request, deliver, execute, jobs, new_id, plugin, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import Job
from siliconie.kernel.testing import TokenAuthentication

from siliconie.container.application.ports import store as containers
from siliconie.identity.application.events import PersonRegistered
from siliconie.identity.testing import make_person
from siliconie.storage.interface.providers import Provider
from siliconie.storage.models import File
from siliconie.verification.application.claims import FILE, REMIND


@plugin("memory", default=True)
class Memory(Provider):
    """Says it keeps every file."""

    label = "Memory"

    def ready(self, ctx):
        return True

    def size(self, ctx, key):
        return 9

    def delete(self, ctx, key):
        pass


class VerificationTestCase(TestCase):
    """The real kernel, identity, container, authority, notifications, storage and verification."""

    def setUp(self):
        super().setUp()
        self.tokens = TokenAuthentication()
        stack = ExitStack()
        stack.enter_context(registry.use("kernel.authentication", self.tokens))
        stack.enter_context(registry.use("storage.provider", Memory()))
        self.addCleanup(stack.close)
        registry.one("kernel.cache").clear()
        registry.one("kernel.rate_limiter").reset()
        with self.captureOnCommitCallbacks(execute=True):
            call_command("siliconie_container_install", stdout=io.StringIO())
            call_command("siliconie_authority_install", stdout=io.StringIO())
        self.root = containers().containers.roots()[0]

    def settle(self):
        for _ in range(50):
            with self.captureOnCommitCallbacks(execute=True):
                moved = deliver() + jobs.run_due(100)
            if not moved:
                break

    def person(self, name="Asha"):
        p = make_person(name, created_at=timezone.now())
        self.tokens.tokens[f"token-{p.id}"] = ActorRef(p.id, "person", proof="test", assurance=2)
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                ctx.emit(PersonRegistered(person=p.id))
        self.settle()
        return p

    def call(self, operation, data=None, by=None, place=None, audience="manage"):
        with self.captureOnCommitCallbacks(execute=True):
            out = execute(Request(operation=operation, input=data, container=self.id_of(place), audience=audience,
                                  credentials=Credentials({"authorization": f"Bearer token-{by.id}"}, "203.0.113.9")))
        self.settle()
        return json.loads(json.dumps(out.data, cls=DjangoJSONEncoder))

    def staff(self, operation, data=None, by=None):
        return self.call(f"verification.review.{operation}", data, by, self.root, audience="platform")

    def mine(self, operation, data=None, by=None):
        return self.call(f"verification.mine.{operation}", data, by, audience="member")

    def id_of(self, place):
        return UUID(str(place["id"])) if isinstance(place, dict) else getattr(place, "id", None) or self.root.id

    def owner(self, name):
        p = self.person(name)
        made = self.call("container.workspace.create", {"kind": "organisation", "name": f"{name} Co"}, p,
                         audience="member")
        return p, made

    def grant(self, person, role, place=None):
        with self.captureOnCommitCallbacks(execute=True):
            call_command("siliconie_authority_grant", str(person.id), role, "--container", str(self.id_of(place)),
                         stdout=io.StringIO())
        self.settle()

    def reviewer(self, name="Rehema"):
        p = self.person(name)
        self.grant(p, "super_admin", self.root)
        return p

    def file(self, person, place=None):
        """A file whose bytes have arrived."""
        at = timezone.now()
        return str(File.objects.create(id=new_id(), container_id=self.id_of(place), name="scan.pdf", size=9,
                                       content_type="application/pdf", provider="memory", key=str(new_id()),
                                       purpose=FILE, created_by=person.id, status="ready", created_at=at,
                                       stored_at=at).id)

    def later(self, days):
        return (timezone.now() + timedelta(days=days)).isoformat()

    def run_reminders(self, claim):
        Job.objects.filter(operation=REMIND, input__id=str(claim), status="queued").update(run_at=timezone.now())
        self.settle()
