from datetime import timedelta

from django.test import SimpleTestCase
from django.utils import timezone

from siliconie.kernel import ActorRef, Forbidden, Invalid, Unauthenticated

from siliconie.identity.domain.rules import in_scope
from siliconie.identity.models import ApiKey, PersonalToken, ServiceAccount
from siliconie.actor.interface import api as actors
from siliconie.kernel.isolation import system_context
from support import PASSWORD, IdentityTestCase


class PersonalTokens(IdentityTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.person()
        self.session = self.sign_in()["token"]

    def issue(self, scopes, **more):
        return self.call("identity.personal_token.issue", {"scopes": scopes, "label": "cli", **more},
                         token=self.session)

    def test_a_token_acts_as_its_person_within_its_scopes(self):
        out = self.issue(["identity.me.read"])
        self.assertTrue(out["token"].startswith("pat_"))
        self.assertEqual(self.call("identity.me.show", key=out["token"])["id"], str(self.p.id))
        with self.assertRaises(Forbidden) as caught:
            self.call("identity.me.update", {"display_name": "X"}, key=out["token"])
        self.assertEqual(caught.exception.code, "outside_scope")
        self.assertNotIn(out["token"], str(list(PersonalToken.objects.values())))

    def test_area_scopes(self):
        out = self.issue(["identity.me.*"])
        self.call("identity.me.update", {"display_name": "Asha K"}, key=out["token"])

    def test_a_token_never_changes_how_its_person_signs_in(self):
        out = self.issue(["*"])
        for op, data in (("identity.password.change", {"new_password": "another long passphrase",
                                                       "current_password": PASSWORD}),
                         ("identity.personal_token.issue", {"scopes": ["identity.me.read"]}),
                         ("identity.account.close", None)):
            with self.subTest(op=op), self.assertRaises(Forbidden) as caught:
                self.call(op, data, key=out["token"])
            self.assertEqual(caught.exception.code, "session_required")

    def test_scopes_are_required_and_checked(self):
        for scopes, code in (([], "required"), (["Not A Scope"], "invalid"),
                             (["identity.me.factors"], "not_for_tokens")):
            with self.assertRaises(Invalid) as caught:
                self.issue(scopes)
            self.assertEqual(caught.exception.fields, {"scopes": code})
        with self.assertRaises(Invalid):
            self.issue(["identity.me.read"], days=400)

    def test_a_token_for_one_container(self):
        out = self.issue(["identity.me.read"], container=str(self.org.id))
        self.call("identity.me.show", key=out["token"])
        elsewhere = self.directory.add("organisation", parent=self.root)
        from support import ANONYMOUS, ME

        for perm in ME:
            self.grants.grant(ANONYMOUS, perm, elsewhere)
        with self.assertRaises(Forbidden) as caught:
            self.call("identity.me.show", key=out["token"], container=elsewhere)
        self.assertEqual(caught.exception.code, "other_container")

    def test_revoked_expired_and_locked_are_refused(self):
        out = self.issue(["identity.me.read"])
        listed = self.call("identity.personal_token.list", token=self.session)
        self.assertEqual([t["prefix"] for t in listed], [out["prefix"]])
        self.call("identity.personal_token.revoke", {"id": out["id"]}, token=self.session)
        with self.assertRaises(Unauthenticated):
            self.call("identity.me.show", key=out["token"])
        out = self.issue(["identity.me.read"])
        PersonalToken.objects.filter(id=out["id"]).update(expires_at=timezone.now() - timedelta(seconds=1))
        with self.assertRaises(Unauthenticated):
            self.call("identity.me.show", key=out["token"])
        out = self.issue(["identity.me.read"])
        with system_context():
            actors.sync(self.p.id, status="locked")
        with self.assertRaises(Unauthenticated):
            self.call("identity.me.show", key=out["token"])

    def test_recovering_the_account_revokes_tokens(self):
        out = self.issue(["identity.me.read"])
        ch = self.call("identity.recovery.start", {"identifier": "asha@example.com"})
        self.call("identity.recovery.finish", {"challenge": ch["challenge"], "code": self.last_code(),
                                               "password": "a fresh passphrase here"})
        with self.assertRaises(Unauthenticated):
            self.call("identity.me.show", key=out["token"])


class ApiKeyScopes(IdentityTestCase):
    def setUp(self):
        super().setUp()
        p = self.person()
        self.token = self.sign_in()["token"]
        admin = ActorRef(p.id, "person")
        for perm in ("identity.service_account.manage", "identity.service_account.read", "identity.api_key.manage"):
            self.grants.grant(admin, perm, self.org)
        self.account = self.call("identity.service_account.create", {"name": "Sync"}, token=self.token,
                                 audience="manage")
        bot = ActorRef(ServiceAccount.objects.get().id, "service")
        self.grants.grant(bot, "identity.service_account.read", self.org)

    def key(self, scopes=None):
        data = {"service_account": self.account["id"]}
        if scopes is not None:
            data["scopes"] = scopes
        return self.call("identity.api_key.issue", data, token=self.token, audience="manage")

    def test_a_key_does_only_what_its_scopes_allow(self):
        self.call("identity.service_account.list", key=self.key()["key"], audience="manage")  # "*" by default
        self.call("identity.service_account.list", key=self.key(["identity.service_account.*"])["key"],
                  audience="manage")
        narrow = self.key(["identity.api_key.manage"])
        self.assertEqual(narrow["scopes"], ["identity.api_key.manage"])
        with self.assertRaises(Forbidden) as caught:
            self.call("identity.service_account.list", key=narrow["key"], audience="manage")
        self.assertEqual(caught.exception.code, "outside_scope")
        self.assertEqual(ApiKey.objects.get(id=narrow["id"]).scopes, ["identity.api_key.manage"])

    def test_scopes_never_add_to_grants(self):
        wide = self.key(["*"])
        with self.assertRaises(Forbidden):
            self.call("identity.api_key.issue", {"service_account": self.account["id"]}, key=wide["key"],
                      audience="manage")


class ScopeMatching(SimpleTestCase):
    def test_matching(self):
        self.assertTrue(in_scope("crm.contact.read", ["*"]))
        self.assertTrue(in_scope("crm.contact.read", ["crm.*"]))
        self.assertTrue(in_scope("crm.contact.read", ["crm.contact.read"]))
        self.assertFalse(in_scope("crm.contact.read", ["crm.contact"]))
        self.assertFalse(in_scope("crmx.contact.read", ["crm.*"]))
        self.assertFalse(in_scope("crm.contact.read", []))
