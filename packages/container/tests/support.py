import io
import json
from contextlib import ExitStack

from django.core.management import call_command
from django.core.serializers.json import DjangoJSONEncoder
from django.test import TestCase
from django.utils import timezone

from siliconie.kernel import ActorRef, Credentials, Request, execute, registry
from siliconie.kernel.testing import GrantAuthorizer, TokenAuthentication

from siliconie.container.application.ports import store
from siliconie.container.interface import manage, member, platform
from siliconie.identity.models import Identifier
from siliconie.identity.testing import make_person

MEMBER, MANAGE, PLATFORM = member.PERMISSIONS, manage.PERMISSIONS, platform.PERMISSIONS


class ContainerTestCase(TestCase):
    """The real container package on the real directory, with people signed in by test tokens and permissions
    granted in memory, as authority will grant them."""

    def setUp(self):
        super().setUp()
        self.tokens = TokenAuthentication()
        self.grants = GrantAuthorizer()
        stack = ExitStack()
        stack.enter_context(registry.use("kernel.authentication", self.tokens))
        stack.enter_context(registry.use("kernel.authorizer", self.grants))
        self.addCleanup(stack.close)
        registry.one("kernel.cache").clear()
        registry.one("kernel.rate_limiter").reset()
        with self.captureOnCommitCallbacks(execute=True):
            call_command("siliconie_container_install", stdout=io.StringIO())
        self.root = store().containers.roots()[0]
        self.kind("team", "Team", parents=["organisation", "team"])

    # Records ----------------------------------------------------------------------------------------------------

    def kind(self, code, name, **options):
        from siliconie.container.application import kinds

        return kinds.ensure(code, name, **options)

    def person(self, email="asha@example.com", name="Asha"):
        now = timezone.now()
        p = make_person(name, created_at=now)
        Identifier.objects.create(person=p, kind="email", value=email, verified_at=now, created_at=now)
        token = f"token-{p.id}"
        self.tokens.tokens[token] = ActorRef(p.id, "person", proof="token")
        return p, token

    def ref(self, container):
        return registry.one("kernel.container_directory").resolve(getattr(container, "id", container))

    def grant(self, person, permissions, container):
        for p in permissions:
            self.grants.grant(ActorRef(person.id, "person"), p, self.ref(container))

    # Calling ----------------------------------------------------------------------------------------------------

    def call(self, operation, data=None, *, token=None, container=None, audience="member"):
        values = {"authorization": f"Bearer {token}"} if token else {}
        cid = getattr(container, "id", container) or self.root.id
        with self.captureOnCommitCallbacks(execute=True):
            out = execute(Request(operation=operation, input=data, container=cid, audience=audience,
                                  credentials=Credentials(values, "203.0.113.9"))).data
        return json.loads(json.dumps(out, cls=DjangoJSONEncoder))  # as a client over the wire sees it

    def workspace(self, token, name="Acme", **extra):
        return self.call("container.workspace.create", {"kind": "organisation", "name": name, **extra},
                         token=token)

    def owner(self, email="owner@example.com"):
        """A person with a workspace they manage, and the permissions an owner gets."""
        p, token = self.person(email, "Owner")
        self.grant(p, MEMBER, self.root)
        org = self.workspace(token)
        self.grant(p, [*MEMBER, *MANAGE], org["id"])
        return p, token, org
