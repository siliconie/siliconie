from contextlib import ExitStack

from django.db import connection
from django.test import TestCase

from siliconie.kernel import (ActorRef, Credentials, Forbidden, Invalid, NotFound, Request, Unauthenticated, execute,
                              registry, types)
from siliconie.kernel.conformance import AuthenticationConformance, AuthorizerConformance
from siliconie.kernel.testing import AttackTests, GrantAuthorizer, LayerTests, StaticDirectory, TokenAuthentication

from siliconie.actor.conformance import ActorConformance
from siliconie.actor.interface import api as actors
from siliconie.identity.application.sessions import ApiKeyAuthentication
from siliconie.identity.testing import make_person
from siliconie.service.application.ports import digest
from siliconie.service.application.signing import KeyAuthentication, KeyAuthorizer
from siliconie.service.interface import api
from siliconie.service.interface.manage import PERMISSIONS, READ
from siliconie.service.models import Account, Key


class Layers(LayerTests):
    package = "siliconie.service"


class ServiceConforms(ActorConformance, TestCase):
    subtype = "service"


class Attacks(AttackTests):
    packages = ["service"]


class KeysConform(AuthenticationConformance, TestCase):
    def make(self):
        return KeyAuthentication()

    def valid(self):
        from datetime import timedelta

        from django.utils import timezone

        from siliconie.kernel import new_id
        from siliconie.service.domain.rules import new_key

        account = Account.objects.create(id=new_id(), container_id=new_id(), name="bot", created_at=timezone.now())
        key, prefix = new_key()
        Key.objects.create(account=account, prefix=prefix, key_hash=digest(key), created_at=timezone.now(),
                           expires_at=timezone.now() + timedelta(days=1), scopes=["*"])
        return Credentials({"authorization": f"Key {key}"}), account.id


class ReachConforms(AuthorizerConformance, TestCase):
    def make(self):
        return KeyAuthorizer()


class ServiceTestCase(TestCase):
    """Real service plug-ins (keys and their reach), with places, grants and an administrator's token in
    memory."""

    def setUp(self):
        super().setUp()
        self.directory = StaticDirectory()
        self.root = self.directory.add("platform")
        self.org = self.directory.add("organisation", parent=self.root)
        self.grants = GrantAuthorizer()
        self.tokens = TokenAuthentication()
        stack = ExitStack()
        stack.enter_context(registry.use("kernel.container_directory", self.directory))
        stack.enter_context(registry.use("kernel.authentication", self.tokens, ApiKeyAuthentication(),
                                         KeyAuthentication()))
        stack.enter_context(registry.use("kernel.authorizer", self.grants, KeyAuthorizer()))
        self.addCleanup(stack.close)
        registry.one("kernel.cache").clear()
        registry.one("kernel.rate_limiter").reset()
        admin = make_person("Asha")
        self.token = "admin-token"
        self.tokens.tokens[self.token] = ActorRef(admin.id, "person", proof="token", assurance=2)
        for p in PERMISSIONS:
            self.grants.grant(ActorRef(admin.id, "person"), p, self.org)

    def call(self, operation, data=None, *, token=None, key=None, container=None):
        values = {"authorization": f"Bearer {token}" if token else f"Key {key}"} if (token or key) else {}
        with self.captureOnCommitCallbacks(execute=True):
            return execute(Request(operation=operation, input=data, container=(container or self.org).id,
                                   audience="manage", credentials=Credentials(values, "203.0.113.9"))).data

    def admin(self, operation, data=None, **kw):
        return self.call(operation, data, token=self.token, **kw)


class Accounts(ServiceTestCase):
    def setUp(self):
        super().setUp()
        self.account = self.admin("service.account.create", {"name": "Billing sync"})
        self.key = self.admin("service.key.issue", {"account": self.account["id"], "days": 30})
        self.bot = ActorRef(Account.objects.get().id, "service")
        self.grants.grant(self.bot, READ, self.org)

    def test_an_account_is_an_actor_of_kind_service(self):
        found = actors.actor(self.bot.id)
        self.assertEqual((found.kind, found.display_name, found.active), ("service", "Billing sync", True))
        self.assertEqual(actors.details(self.bot.id)["container"], self.org.id)
        self.assertTrue(types.is_a("service", "actor"))
        self.assertEqual(api.account(self.bot.id)["container"], self.org.id)

    def test_a_key_acts_as_its_account_in_its_place_and_is_kept_only_as_a_digest(self):
        listed = self.call("service.account.list", key=self.key["key"])
        self.assertEqual([a["name"] for a in listed], ["Billing sync"])
        kept = Key.objects.get()
        self.assertNotEqual(kept.key_hash, self.key["key"])
        self.assertEqual(kept.key_hash, digest(self.key["key"]))
        self.assertTrue(self.key["key"].startswith(self.key["prefix"]))
        self.assertNotIn("key", self.admin("service.key.list", {"id": self.account["id"]})[0])

    def test_a_test_key_starts_sk_test_and_works_like_any_key(self):
        test = self.admin("service.key.issue", {"account": self.account["id"], "days": 30, "test": True})
        self.assertTrue(test["key"].startswith("sk_test_") and test["prefix"].startswith("sk_test_"))
        self.assertEqual((test["test"], self.key["test"], self.key["key"].startswith("sk_test_")), (True, False, False))
        self.assertEqual([a["name"] for a in self.call("service.account.list", key=test["key"])], ["Billing sync"])

    def test_a_key_is_refused_outside_its_place(self):
        elsewhere = self.directory.add()
        self.grants.grant(self.bot, READ, elsewhere)
        with self.assertRaises(Forbidden) as caught:
            self.call("service.account.list", key=self.key["key"], container=elsewhere)
        self.assertEqual(caught.exception.code, "other_container")

    def test_a_key_is_held_to_its_scopes(self):
        narrow = self.admin("service.key.issue", {"account": self.account["id"], "scopes": ["service.key.*"]})
        with self.assertRaises(Forbidden) as caught:
            self.call("service.account.list", key=narrow["key"])
        self.assertEqual(caught.exception.code, "outside_scope")

    def test_a_revoked_key_or_disabled_account_is_refused(self):
        self.admin("service.key.revoke", {"id": self.key["id"]})
        with self.assertRaises(Unauthenticated):
            self.call("service.account.list", key=self.key["key"])
        key = self.admin("service.key.issue", {"account": self.account["id"]})
        self.admin("service.account.disable", {"id": self.account["id"]})
        with self.assertRaises(Unauthenticated):
            self.call("service.account.list", key=key["key"])
        self.assertEqual(actors.actor(self.bot.id).status, "locked")
        with self.assertRaises(Invalid):
            self.admin("service.key.issue", {"account": self.account["id"]})

    def test_another_places_accounts_and_keys_cannot_be_reached(self):
        elsewhere = self.directory.add()
        admin = self.tokens.tokens[self.token]
        for p in PERMISSIONS:  # an administrator there too: still not of this place's accounts
            self.grants.grant(ActorRef(admin.id, "person"), p, elsewhere)
        with self.assertRaises(NotFound):
            self.admin("service.key.list", {"id": self.account["id"]}, container=elsewhere)
        with self.assertRaises(NotFound):
            self.admin("service.key.revoke", {"id": self.key["id"]}, container=elsewhere)

    def test_scopes_never_add_to_grants(self):
        wide = self.admin("service.key.issue", {"account": self.account["id"], "scopes": ["*"]})
        with self.assertRaises(Forbidden):
            self.call("service.key.issue", {"account": self.account["id"]}, key=wide["key"])

    def test_lifetime_and_scopes_are_checked(self):
        for bad in ({"days": 0}, {"days": 4000}, {"scopes": []}, {"scopes": ["Not A Scope"]}):
            with self.assertRaises(Invalid):
                self.admin("service.key.issue", {"account": self.account["id"], **bad})

    def test_a_persons_token_is_still_identitys_and_an_unknown_key_is_refused(self):
        with self.assertRaises(Unauthenticated) as caught:
            self.call("service.account.list", key="sk_not-a-real-key")
        self.assertEqual(caught.exception.code, "invalid_api_key")
        with self.assertRaises(Unauthenticated):  # identity's plug-in answers for pat_ tokens, not service
            self.call("service.account.list", key="pat_not-a-real-token")


class Moved(TestCase):
    def test_identitys_tables_are_gone(self):
        tables = connection.introspection.table_names()
        self.assertIn("service_account", tables)
        self.assertNotIn("identity_service_account", tables)
        self.assertNotIn("identity_api_key", tables)
