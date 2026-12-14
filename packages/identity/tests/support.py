import re
from contextlib import ExitStack

from django.core import mail
from django.test import TestCase
from django.utils import timezone

from siliconie.kernel import ANONYMOUS, Credentials, Request, execute, registry
from siliconie.kernel.testing import GrantAuthorizer, StaticDirectory

from siliconie.identity.manifest import ANONYMOUS as ANONYMOUS_PERMISSIONS, ME  # noqa: F401 - used by tests
from siliconie.identity.models import Credential, Identifier
from siliconie.identity.testing import make_person
from siliconie.identity.application.passwords import BreachedPasswords, hash_password
from siliconie.identity.application.sessions import AssuranceAuthorizer

PASSWORD = "correct horse battery staple"


class KnownBreaches(BreachedPasswords):
    plugin = "known"
    known = {"password1234"}

    def breached(self, password):
        return password in self.known


class IdentityTestCase(TestCase):
    """Real identity plug-ins, with containers and grants kept in memory. Everyone may sign in and manage their
    own account, as authority will grant by default."""

    def setUp(self):
        super().setUp()
        self.directory = StaticDirectory()
        self.root = self.directory.add("platform")
        self.org = self.directory.add("organisation", parent=self.root)
        self.grants = GrantAuthorizer()
        self.assurance = AssuranceAuthorizer()
        stack = ExitStack()
        stack.enter_context(registry.use("kernel.container_directory", self.directory))
        stack.enter_context(registry.use("kernel.authorizer", self.grants, self.assurance))
        stack.enter_context(registry.use("identity.breached_passwords", KnownBreaches()))
        self.addCleanup(stack.close)
        registry.one("kernel.cache").clear()
        registry.one("kernel.rate_limiter").reset()
        for container in (self.root, self.org):
            for p in (*ANONYMOUS_PERMISSIONS, *ME):
                self.grants.grant(ANONYMOUS, p, container)

    # Calling -----------------------------------------------------------------------------------------------

    def call(self, operation, data=None, *, token=None, key=None, audience="member", container=None, agent=""):
        values = {"user-agent": agent} if agent else {}
        if token:
            values["authorization"] = f"Bearer {token}"
        if key:
            values["authorization"] = f"Key {key}"
        container = container or self.org
        with self.captureOnCommitCallbacks(execute=True):
            return execute(Request(operation=operation, input=data, container=container.id, audience=audience,
                                   credentials=Credentials(values, "203.0.113.9"))).data

    def last_code(self):
        return re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)

    # People ------------------------------------------------------------------------------------------------

    def person(self, email="asha@example.com", password=PASSWORD):
        now = timezone.now()
        person = make_person("Asha", created_at=now)
        Identifier.objects.create(person=person, kind="email", value=email, verified_at=now, created_at=now)
        if password:
            Credential.objects.create(person=person, method="password", data={"hash": hash_password(password)},
                                      created_at=now)
        return person

    def sign_in(self, email="asha@example.com", password=PASSWORD, audience="member", agent=""):
        ch = self.call("identity.sign_in.start", {"identifier": email}, audience=audience)
        return self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": password},
                         audience=audience, agent=agent)
