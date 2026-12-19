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
from siliconie.kernel.context import Context
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import TokenAuthentication

from siliconie.container.application.ports import store as containers
from siliconie.container.interface import api as places
from siliconie.identity.application.events import PersonRegistered
from siliconie.identity.testing import make_person
from siliconie.storage.interface.providers import Provider
from siliconie.storage.models import File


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


class TenderBase(TestCase):
    """The real kernel, identity, container, authority, notifications, storage and the packages tender is built from."""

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
        """Deliver events and run due jobs until nothing is left."""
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

    def join(self, person, place):
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.id_of(place)) as ctx:
                places.admit(ctx, self.id_of(place), person.id)
        self.settle()

    def ctx(self, person, place):
        return Context(actor=ActorRef(person.id, "person", assurance=2),
                       container=registry.one("kernel.container_directory").resolve(self.id_of(place)),
                       request_id=new_id(), now=timezone.now())

    def file(self, person, place=None, purpose="tender.bid"):
        """A file whose bytes have arrived."""
        at = timezone.now()
        return str(File.objects.create(id=new_id(), container_id=self.id_of(place), name="scan.pdf", size=9,
                                       content_type="application/pdf", provider="memory", key=str(new_id()),
                                       purpose=purpose, created_by=person.id, status="ready", created_at=at,
                                       stored_at=at).id)

    def day(self, days):
        return (timezone.now() + timedelta(days=days)).date().isoformat()

    def anyone(self, operation, data=None):
        """Without signing in."""
        with self.captureOnCommitCallbacks(execute=True):
            out = execute(Request(operation=operation, input=data, container=self.root.id,
                                  credentials=Credentials({}, "203.0.113.9")))
        return json.loads(json.dumps(out.data, cls=DjangoJSONEncoder))
