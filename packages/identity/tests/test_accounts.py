import io

from django.core import mail
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from siliconie.kernel import ActorRef, Conflict, Credentials, Forbidden, Invalid, SYSTEM, Unauthenticated
from siliconie.kernel.conformance import AuthenticationConformance, AuthorizerConformance
from siliconie.kernel.models import SettingValue
from siliconie.kernel.settings import changed
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.identity.domain import totp
from siliconie.identity.domain.errors import Rejected
from siliconie.identity.domain.identifiers import normalise
from siliconie.identity.models import ApiKey, Identifier, Person, ServiceAccount, Session
from siliconie.identity.application.sessions import (ApiKeyAuthentication, AssuranceAuthorizer, SessionAuthentication,
                                                      issue_key)
from siliconie.actor.interface import api as actors
from support import PASSWORD, IdentityTestCase


def open_signup(container):
    from django.utils import timezone

    SettingValue.objects.create(container_id=container.id, key="identity.signup.open", value=True,
                                updated_at=timezone.now())
    changed("identity.signup.open")


class SignUp(IdentityTestCase):
    def test_signing_up_proves_the_identifier(self):
        open_signup(self.org)
        ch = self.call("identity.sign_up.start", {"identifier": "New@Example.com", "display_name": "Neema"})
        out = self.call("identity.sign_up.finish", {"challenge": ch["challenge"], "code": self.last_code(),
                                                    "password": PASSWORD})
        self.assertEqual(out["status"], "signed_in")
        me = self.call("identity.me.show", token=out["token"])
        self.assertEqual(me["identifiers"][0]["value"], "new@example.com")
        self.assertEqual(me["display_name"], "Neema")

    def test_sign_up_is_closed_unless_opened(self):
        with self.assertRaises(Forbidden) as caught:
            self.call("identity.sign_up.start", {"identifier": "new@example.com"})
        self.assertEqual(caught.exception.code, "signup_closed")

    def test_a_taken_identifier_gets_the_same_answer_and_a_notice(self):
        open_signup(self.org)
        self.person()
        ch = self.call("identity.sign_up.start", {"identifier": "asha@example.com"})
        self.assertEqual(ch["sent"], "email")
        self.assertEqual(mail.outbox[-1].subject, "You already have an account")
        with self.assertRaises(Unauthenticated):
            self.call("identity.sign_up.finish", {"challenge": ch["challenge"], "code": "000000",
                                                  "password": PASSWORD})

    def test_weak_and_breached_passwords_are_refused(self):
        open_signup(self.org)
        for password, code in (("short", "too_short"), ("password1234", "breached")):
            ch = self.call("identity.sign_up.start", {"identifier": f"{code}@example.com"})
            with self.assertRaises(Invalid) as caught:
                self.call("identity.sign_up.finish", {"challenge": ch["challenge"], "code": self.last_code(),
                                                      "password": password})
            self.assertEqual(caught.exception.fields, {"password": code})


def no_codes(container):
    from django.utils import timezone

    SettingValue.objects.create(container_id=container.id, key="identity.signup.verify", value=False,
                                updated_at=timezone.now())
    changed("identity.signup.verify")


class SignUpWithoutCode(IdentityTestCase):
    def setUp(self):
        super().setUp()
        open_signup(self.org)

    def register(self, email="new@example.com", password=PASSWORD):
        return self.call("identity.sign_up.register", {"identifier": email, "display_name": "Neema",
                                                       "password": password})

    def test_a_code_is_asked_for_unless_turned_off(self):
        self.assertEqual(self.call("identity.sign_up.options"), {"open": True, "needs_code": True})
        with self.assertRaises(Forbidden) as caught:
            self.register()
        self.assertEqual(caught.exception.code, "code_needed")
        no_codes(self.org)
        self.assertEqual(self.call("identity.sign_up.options"), {"open": True, "needs_code": False})

    def test_the_address_stays_unverified_and_signs_in_with_the_password(self):
        no_codes(self.org)
        out = self.register()
        self.assertEqual(out["status"], "signed_in")
        self.assertEqual(len(mail.outbox), 0)
        me = self.call("identity.me.show", token=out["token"])
        self.assertEqual([(i["value"], i["verified"]) for i in me["identifiers"]], [("new@example.com", False)])
        again = self.sign_in("new@example.com")
        self.assertEqual(again["status"], "signed_in")
        with self.assertRaises(Invalid) as caught:
            self.register()
        self.assertEqual(caught.exception.fields, {"identifier": "taken"})

    def test_proving_it_later_verifies_it(self):
        no_codes(self.org)
        token = self.register()["token"]
        ch = self.call("identity.identifier.add", {"identifier": "new@example.com"}, token=token)
        self.call("identity.identifier.verify", {"challenge": ch["challenge"], "code": self.last_code()},
                  token=token)
        me = self.call("identity.me.show", token=token)
        self.assertEqual([(i["value"], i["verified"]) for i in me["identifiers"]], [("new@example.com", True)])
        self.assertEqual(Identifier.objects.count(), 1)

    def test_the_true_owner_takes_back_an_unproved_claim(self):
        no_codes(self.org)
        squatter = self.register("asha@example.com")["token"]
        self.call("identity.me.show", token=squatter)
        SettingValue.objects.filter(key="identity.signup.verify").delete()
        changed("identity.signup.verify")
        ch = self.call("identity.sign_up.start", {"identifier": "asha@example.com", "display_name": "Asha"})
        out = self.call("identity.sign_up.finish", {"challenge": ch["challenge"], "code": self.last_code(),
                                                    "password": PASSWORD})
        me = self.call("identity.me.show", token=out["token"])
        self.assertEqual([(i["value"], i["verified"]) for i in me["identifiers"]], [("asha@example.com", True)])
        self.assertEqual(Identifier.objects.filter(value="asha@example.com").count(), 1)


class Recovery(IdentityTestCase):
    def test_recovery_sets_a_password_and_ends_sessions(self):
        self.person()
        token = self.sign_in()["token"]
        ch = self.call("identity.recovery.start", {"identifier": "asha@example.com"})
        self.call("identity.recovery.finish", {"challenge": ch["challenge"], "code": self.last_code(),
                                               "password": "a fresh passphrase here"})
        with self.assertRaises(Unauthenticated):
            self.call("identity.me.show", token=token)
        self.assertEqual(self.sign_in(password="a fresh passphrase here")["status"], "signed_in")

    def test_unknown_identifiers_get_the_same_answer_and_nothing_is_sent(self):
        ch = self.call("identity.recovery.start", {"identifier": "nobody@example.com"})
        self.assertEqual(ch["sent"], "email")
        self.assertEqual(mail.outbox, [])


class Identifiers(IdentityTestCase):
    def setUp(self):
        super().setUp()
        self.person()
        self.token = self.sign_in()["token"]

    def test_adding_an_identifier_needs_its_code(self):
        ch = self.call("identity.identifier.add", {"identifier": "neema@example.com"}, token=self.token)
        self.assertEqual(ch["sent"], "email")
        self.assertFalse(Identifier.objects.filter(value="neema@example.com").exists())
        done = self.call("identity.identifier.verify", {"challenge": ch["challenge"], "code": self.last_code()},
                         token=self.token)
        self.assertTrue(done["verified"])

    def test_phone_numbers_need_an_sms_channel(self):
        with self.assertRaises(Invalid) as caught:
            self.call("identity.identifier.add", {"identifier": "+255 712 345 678"}, token=self.token)
        self.assertEqual(caught.exception.fields, {"identifier": "channel_unavailable"})

    def test_the_last_identifier_cannot_be_removed(self):
        ident = Identifier.objects.get()
        with self.assertRaises(Conflict):
            self.call("identity.identifier.remove", {"id": str(ident.id)}, token=self.token)

    def test_normalising(self):
        self.assertEqual(normalise(" Asha@Example.COM "), ("email", "asha@example.com"))
        self.assertEqual(normalise("+255 (712) 345-678"), ("phone", "+255712345678"))
        for bad in ("0712345678", "not an address", ""):
            with self.assertRaises(Rejected):
                normalise(bad)


class ServiceAccounts(IdentityTestCase):
    def setUp(self):
        super().setUp()
        p = self.person()
        self.token = self.sign_in()["token"]
        self.admin = ActorRef(p.id, "person")
        for perm in ("identity.service_account.manage", "identity.service_account.read", "identity.api_key.manage"):
            self.grants.grant(self.admin, perm, self.org)
        self.account = self.call("identity.service_account.create", {"name": "Billing sync"}, token=self.token,
                                 audience="manage")
        self.key = self.call("identity.api_key.issue", {"service_account": self.account["id"], "days": 30},
                             token=self.token, audience="manage")
        self.bot = ActorRef(ServiceAccount.objects.get().id, "service")
        self.grants.grant(self.bot, "identity.service_account.read", self.org)

    def test_a_key_acts_as_its_service_account_in_its_container(self):
        listed = self.call("identity.service_account.list", key=self.key["key"], audience="manage")
        self.assertEqual([a["name"] for a in listed], ["Billing sync"])
        self.assertNotEqual(ApiKey.objects.get().key_hash, self.key["key"])

    def test_a_key_is_refused_outside_its_container(self):
        elsewhere = self.directory.add()
        self.grants.grant(self.bot, "identity.service_account.read", elsewhere)
        with self.assertRaises(Forbidden) as caught:
            self.call("identity.service_account.list", key=self.key["key"], audience="manage", container=elsewhere)
        self.assertEqual(caught.exception.code, "other_container")

    def test_a_revoked_key_or_disabled_account_is_refused(self):
        self.call("identity.api_key.revoke", {"id": self.key["id"]}, token=self.token, audience="manage")
        with self.assertRaises(Unauthenticated):
            self.call("identity.service_account.list", key=self.key["key"], audience="manage")
        key = self.call("identity.api_key.issue", {"service_account": self.account["id"]}, token=self.token,
                        audience="manage")
        self.call("identity.service_account.disable", {"id": self.account["id"]}, token=self.token,
                  audience="manage")
        with self.assertRaises(Unauthenticated):
            self.call("identity.service_account.list", key=key["key"], audience="manage")


class PlatformStaff(IdentityTestCase):
    def setUp(self):
        super().setUp()
        self.target = self.person("target@example.com")
        self.staff = self.person("staff@example.com")
        actor = ActorRef(self.staff.id, "person")
        for perm in ("identity.person.read", "identity.person.lock", "identity.person.sessions",
                     "identity.person.factors"):
            self.grants.grant(actor, perm, self.root)
        # Platform staff sign in with two factors.
        Session.objects.all().delete()
        out = self.sign_in("staff@example.com")
        Session.objects.filter(id=out["session"]).update(assurance=2)
        self.token = out["token"]

    def staff_call(self, op, data):
        return self.call(op, data, token=self.token, audience="platform", container=self.root)

    def test_locking_a_person_ends_their_sessions_and_sign_in(self):
        victim = self.sign_in("target@example.com")["token"]
        self.staff_call("identity.person.lock", {"id": str(self.target.id)})
        with self.assertRaises(Unauthenticated):
            self.call("identity.me.show", token=victim)
        with self.assertRaises(Unauthenticated):
            self.sign_in("target@example.com")
        self.staff_call("identity.person.unlock", {"id": str(self.target.id)})
        self.assertEqual(self.sign_in("target@example.com")["status"], "signed_in")

    def test_finding_a_person(self):
        found = self.staff_call("identity.person.find", {"identifier": "TARGET@example.com"})
        self.assertEqual(found["person"], str(self.target.id))

    def test_an_unproved_address_finds_nobody(self):
        Identifier.objects.filter(value="target@example.com").update(verified_at=None)
        self.assertIsNone(self.staff_call("identity.person.find", {"identifier": "target@example.com"})["person"])

    def test_an_invitation_by_email_does_not_go_to_an_unproved_claim(self):
        from siliconie.identity.application.invite import invite
        from siliconie.kernel.isolation import system_context

        Identifier.objects.filter(value="target@example.com").update(verified_at=None)
        with system_context() as ctx:
            person, created, _ch = invite(ctx, "target@example.com")
        self.assertTrue(created)
        self.assertNotEqual(person, self.target.id)
        self.assertTrue(Identifier.objects.get(value="target@example.com").verified_at)

    def test_member_interface_cannot_reach_staff_operations(self):
        from siliconie.kernel import NotFound

        with self.assertRaises(NotFound):
            self.call("identity.person.lock", {"id": str(self.target.id)}, token=self.token, audience="member",
                      container=self.root)


class PersonalDataAndClosing(IdentityTestCase):
    def test_closing_leaves_a_nameless_tombstone(self):
        p = self.person()
        token = self.sign_in()["token"]
        self.call("identity.account.close", token=token)
        found = actors.actor(p.id)
        self.assertEqual((found.status, found.display_name), ("closed", ""))
        self.assertFalse(Identifier.objects.exists())
        with self.assertRaises(Unauthenticated):
            self.call("identity.me.show", token=token)

    def test_export_and_erase_through_the_kernel(self):
        p = self.person()
        self.grants.grant(SYSTEM, "kernel.personal_data.export", self.org)
        self.grants.grant(SYSTEM, "kernel.personal_data.erase", self.org)
        out = io.StringIO()
        call_command("siliconie_personal_data", "export", container=str(self.org.id), person=str(p.id), stdout=out)
        self.assertIn("asha@example.com", out.getvalue())
        call_command("siliconie_personal_data", "erase", container=str(self.org.id), person=str(p.id),
                     stdout=io.StringIO())
        self.assertFalse(Identifier.objects.exists())


class Invite(IdentityTestCase):
    def test_the_first_administrator_signs_in_with_the_emailed_code(self):
        out = io.StringIO()
        with self.captureOnCommitCallbacks(execute=True):
            call_command("siliconie_identity_invite", email="Admin@Example.com", stdout=out)
        challenge = out.getvalue().split("challenge ")[1].split(".")[0]
        self.assertNotIn(self.last_code(), out.getvalue())
        done = self.call("identity.sign_in.prove", {"challenge": challenge, "proof": self.last_code()})
        self.assertEqual(done["status"], "signed_in")
        self.assertEqual(Person.objects.get().identifiers.get().value, "admin@example.com")


class Totp(SimpleTestCase):
    def test_rfc_6238_vector(self):
        secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # "12345678901234567890"
        self.assertEqual(totp.code_at(secret, 59 // 30), "287082")
        self.assertEqual(totp.verify(secret, "287082", at=59), 1)
        self.assertIsNone(totp.verify(secret, "287082", at=59, last_counter=1))


# Conformance and generated attacks -----------------------------------------------------------------------------

class SessionsConform(AuthenticationConformance, IdentityTestCase):
    def make(self):
        return SessionAuthentication()

    def valid(self):
        p = self.person()
        return Credentials({"authorization": f"Bearer {self.sign_in()['token']}"}), p.id


class ApiKeysConform(AuthenticationConformance, TestCase):
    def make(self):
        return ApiKeyAuthentication()

    def valid(self):
        from django.utils import timezone

        account = ServiceAccount.objects.create(container_id=SYSTEM.id, name="bot", created_at=timezone.now())
        key, prefix, key_hash = issue_key()
        ApiKey.objects.create(service_account=account, prefix=prefix, key_hash=key_hash, created_at=timezone.now(),
                              expires_at=timezone.now() + timezone.timedelta(days=1))
        return Credentials({"authorization": f"Key {key}"}), account.id


class AssuranceConforms(AuthorizerConformance, TestCase):
    def make(self):
        return AssuranceAuthorizer()


class IdentityAttacks(AttackTests):
    packages = ["identity"]


class IdentityLayers(LayerTests):
    package = "siliconie.identity"
