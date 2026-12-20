import io
import json
from contextlib import ExitStack

from django.core.management import call_command
from django.core.serializers.json import DjangoJSONEncoder
from django.test import TestCase
from django.utils import timezone

from siliconie.kernel import ActorRef, Credentials, Request, deliver, execute, new_id, registry
from siliconie.kernel.context import Context
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import TokenAuthentication

from siliconie.container.application.ports import store as containers
from siliconie.identity.application.events import PersonRegistered
from siliconie.identity.models import Identifier
from siliconie.identity.testing import make_person


class ForksTestCase(TestCase):
    """The real kernel, identity, container, authority, notifications, approvals, thread, proposals and forks. People
    sign in with test tokens; every permission comes from authority."""

    def setUp(self):
        super().setUp()
        self.tokens = TokenAuthentication()
        stack = ExitStack()
        stack.enter_context(registry.use("kernel.authentication", self.tokens))
        self.addCleanup(stack.close)
        registry.one("kernel.cache").clear()
        registry.one("kernel.rate_limiter").reset()
        with self.captureOnCommitCallbacks(execute=True):
            call_command("siliconie_container_install", stdout=io.StringIO())
            call_command("siliconie_authority_install", stdout=io.StringIO())
        self.root = containers().containers.roots()[0]
        from siliconie.container.application import kinds

        kinds.ensure("team", "Team", parents=["organisation", "team"])

    def settle(self):
        """Deliver events and run due jobs until nothing is left."""
        from siliconie.kernel import jobs

        for _ in range(50):
            with self.captureOnCommitCallbacks(execute=True):
                moved = deliver() + jobs.run_due(100)
            if not moved:
                break

    def person(self, name="Asha"):
        """Someone who signed up: a member of the root, with the root's default roles."""
        now = timezone.now()
        p = make_person(name, created_at=now)
        Identifier.objects.create(person=p, kind="email", value=f"{name.lower()}-{p.id.hex[:6]}@example.com",
                                  verified_at=now, created_at=now)
        token = f"token-{p.id}"
        self.tokens.tokens[token] = ActorRef(p.id, "person", proof="test", assurance=2)
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                ctx.emit(PersonRegistered(person=p.id))
        self.settle()
        return p, token

    def call(self, operation, data=None, *, token=None, container=None, audience="member"):
        values = {"authorization": f"Bearer {token}"} if token else {}
        cid = getattr(container, "id", container) or self.root.id
        with self.captureOnCommitCallbacks(execute=True):
            out = execute(Request(operation=operation, input=data, container=cid, audience=audience,
                                  credentials=Credentials(values, "203.0.113.9"))).data
        self.settle()
        return json.loads(json.dumps(out, cls=DjangoJSONEncoder))

    def ref(self, container):
        return registry.one("kernel.container_directory").resolve(getattr(container, "id", container))

    def ctx(self, person, container):
        return Context(actor=ActorRef(person.id, "person"), container=self.ref(container), request_id=new_id(),
                       now=timezone.now())

    def workspace(self, token, name="Acme", **extra):
        return self.call("container.workspace.create", {"kind": "organisation", "name": name, **extra}, token=token)

    def owner(self, name="Owner"):
        p, token = self.person(name)
        return p, token, self.workspace(token, name=f"{name} Co")

    def as_system(self, operation, data=None, container=None):
        cid = getattr(container, "id", container) or self.root.id
        with self.captureOnCommitCallbacks(execute=True):
            out = execute(Request(operation=operation, input=data, container=cid), system=True).data
        self.settle()
        return out

    def grant_command(self, person, role, container=None):
        args = [str(person.id), role] + (["--container", str(getattr(container, "id", container))] if container else [])
        with self.captureOnCommitCallbacks(execute=True):
            call_command("siliconie_authority_grant", *args, stdout=io.StringIO())
        self.settle()

    def join(self, person, place):
        """Make someone a member of a place."""
        from uuid import UUID

        from siliconie.container.interface import api as containers

        with self.captureOnCommitCallbacks(execute=True):
            with system_context(UUID(place["id"])) as ctx:
                containers.admit(ctx, UUID(place["id"]), person.id)
        self.settle()
