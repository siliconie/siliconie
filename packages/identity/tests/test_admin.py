from django.core import mail
from django.utils import timezone

from siliconie.kernel import SYSTEM, ActorRef, Forbidden, Invalid, deliver, jobs
from siliconie.kernel.models import SettingValue
from siliconie.kernel.settings import changed

from siliconie.identity.models import Person, Session
from siliconie.actor.interface import api as actors
from support import PASSWORD, IdentityTestCase


def sent():
    deliver()  # the test settings relay events, so listeners run when asked
    jobs.run_due(100)
    return [(m.to[0], m.subject) for m in mail.outbox]


class Mail(IdentityTestCase):
    def setUp(self):
        super().setUp()
        for container in (self.root, self.org):
            self.grants.grant(SYSTEM, "kernel.delivery.dispatch", container)


class Notices(Mail):
    def setUp(self):
        super().setUp()
        self.p = self.person()

    def test_a_sign_in_from_a_new_device(self):
        self.sign_in(agent="Phone/1")
        self.sign_in(agent="Phone/1")
        self.assertEqual(sent(), [])  # the first sign-in and a known device are not news
        self.sign_in(agent="Laptop/2")
        self.assertEqual(sent(), [("asha@example.com", "New sign-in to your account")])
        self.assertIn("Laptop/2", mail.outbox[-1].body)
        self.assertIn("203.0.113.9", mail.outbox[-1].body)

    def test_sessions_show_where_they_came_from(self):
        token = self.sign_in(agent="Phone/1")["token"]
        listed = self.call("identity.sessions.list", token=token)
        self.assertEqual((listed[0]["device"], listed[0]["address"]), ("Phone/1", "203.0.113.9"))

    def test_credential_identifier_and_token_changes(self):
        token = self.sign_in()["token"]
        self.call("identity.password.change", {"current_password": PASSWORD,
                                               "new_password": "another long passphrase"}, token=token)
        ch = self.call("identity.identifier.add", {"identifier": "neema@example.com"}, token=token)
        self.call("identity.identifier.verify", {"challenge": ch["challenge"], "code": self.last_code()},
                  token=token)
        self.call("identity.personal_token.issue", {"scopes": ["identity.me.read"]}, token=token)
        notices = [m for m in sent() if not m[1].startswith("Your code")]
        self.assertEqual(notices, [("asha@example.com", "How you sign in has changed"),
                                   ("asha@example.com", "An address was added to your account"),
                                   ("asha@example.com", "An access token was made")])

    def test_in_the_persons_language(self):
        Person.objects.update(locale="sw")
        token = self.sign_in()["token"]
        self.call("identity.personal_token.issue", {"scopes": ["identity.me.read"]}, token=token)
        self.assertEqual(sent(), [("asha@example.com", "Tokeni ya ufikiaji imeundwa")])

    def test_notices_can_be_turned_off(self):
        SettingValue.objects.create(container_id=self.root.id, key="identity.notices", value=["tokens"],
                                    updated_at=timezone.now())
        changed("identity.notices")
        token = self.sign_in()["token"]
        self.call("identity.password.change", {"current_password": PASSWORD,
                                               "new_password": "another long passphrase"}, token=token)
        self.assertEqual(sent(), [])


class StaffTools(Mail):
    def setUp(self):
        super().setUp()
        self.staff = self.person("staff@example.com")
        actor = ActorRef(self.staff.id, "person")
        for perm in ("identity.person.read", "identity.person.manage", "identity.person.lock",
                     "identity.person.sessions"):
            self.grants.grant(actor, perm, self.root)
        out = self.sign_in("staff@example.com")
        Session.objects.filter(id=out["session"]).update(assurance=2)
        self.token = out["token"]

    def staff_call(self, op, data=None):
        return self.call(op, data, token=self.token, audience="platform", container=self.root)

    def test_making_an_account_for_someone(self):
        made = self.staff_call("identity.person.create", {"email": "New@Example.com", "display_name": "Neema"})
        self.assertTrue(made["created"])
        self.assertIn(("new@example.com", "An account was made for you"), sent())
        again = self.staff_call("identity.person.create", {"email": "new@example.com"})
        self.assertEqual((again["id"], again["created"]), (made["id"], False))
        ch = self.call("identity.sign_in.start", {"identifier": "new@example.com", "method": "email_code"})
        done = self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": self.last_code()})
        self.assertEqual(done["status"], "signed_in")

    def test_a_person_brought_from_another_system_is_not_told_but_can_sign_in(self):
        from siliconie.identity.interface import api
        from siliconie.kernel.isolation import system_context

        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.root.id) as ctx:
                person, created = api.bring_person(ctx, "Old.Merchant@Example.com", "Old Merchant")
                again, created_again = api.bring_person(ctx, "old.merchant@example.com")
        deliver()
        self.assertEqual((created, created_again, again), (True, False, person))
        self.assertNotIn("old.merchant@example.com", [to for to, _ in sent()])
        ch = self.call("identity.sign_in.start", {"identifier": "old.merchant@example.com", "method": "email_code"})
        done = self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": self.last_code()})
        self.assertEqual(done["status"], "signed_in")

    def test_a_person_brought_with_their_old_password_signs_in_with_it(self):
        import bcrypt
        from django.test import override_settings

        from siliconie.identity.application.ports import store
        from siliconie.identity.interface import api
        from siliconie.kernel.isolation import system_context

        old = bcrypt.hashpw(b"old-secret-9", bcrypt.gensalt(rounds=4)).decode().replace("$2b$", "$2y$", 1)
        hashers = ["django.contrib.auth.hashers.Argon2PasswordHasher",
                   "django.contrib.auth.hashers.BCryptPasswordHasher"]
        with override_settings(PASSWORD_HASHERS=hashers):
            with system_context(self.root.id) as ctx:
                person, _ = api.bring_person(ctx, "old.payer@example.com", "Old Payer")
            self.assertTrue(api.bring_password(person, "bcrypt$" + old.replace("$2y$", "$2b$", 1)))
            self.assertFalse(api.bring_password(person, "bcrypt$" + old))  # one is there: it stays
            ch = self.call("identity.sign_in.start", {"identifier": "old.payer@example.com"})
            with self.assertRaises(Exception):
                self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": "wrong-secret-9"})
            ch = self.call("identity.sign_in.start", {"identifier": "old.payer@example.com"})
            done = self.call("identity.sign_in.prove", {"challenge": ch["challenge"], "proof": "old-secret-9"})
            self.assertEqual(done["status"], "signed_in")
            kept = store().credentials.get(person, "password", confirmed=None).data["hash"]
            self.assertTrue(kept.startswith("argon2"))  # rehashed with the current scheme

    def test_listing_people_a_page_at_a_time(self):
        for i in range(3):
            self.person(f"p{i}@example.com")
        first = self.staff_call("identity.person.list", {"limit": 2})
        rest = self.staff_call("identity.person.list", {"limit": 2, "cursor": first["next"]})
        self.assertEqual(len(first["items"]) + len(rest["items"]), 4)
        self.assertIsNone(rest["next"])
        found = self.staff_call("identity.person.list", {"text": "P1@"})
        self.assertEqual(len(found["items"]), 1)
        self.assertEqual(self.staff_call("identity.person.list", {"status": "locked"})["items"], [])
        with self.assertRaises(Invalid):
            self.staff_call("identity.person.list", {"status": "gone"})

    def test_filtering_people_asks_actor_inside_one_query(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from siliconie.identity.application.ports import store

        self.person("p1@example.com")
        with CaptureQueriesContext(connection) as seen:
            found = store().people.page(None, 10, status="active", text="p1")
        people = [q["sql"] for q in seen.captured_queries if '"identity_person"' in q["sql"]]
        self.assertEqual(len(people), 1)  # the actor filters ran inside it, as subqueries
        self.assertIn('"actor_actor"', people[0])
        self.assertEqual(len(found), 1)

    def test_updating_closing_and_sessions(self):
        target = self.person("target@example.com")
        self.sign_in("target@example.com", agent="Phone/1")
        listed = self.staff_call("identity.person.sessions.list", {"id": str(target.id)})
        self.assertEqual(listed[0]["device"], "Phone/1")
        shown = self.staff_call("identity.person.update", {"id": str(target.id), "display_name": "Target T",
                                                           "handle": "target"})
        self.assertEqual((shown["display_name"], shown["handle"]), ("Target T", "target"))
        self.staff_call("identity.person.close", {"id": str(target.id)})
        self.assertEqual(actors.actor(target.id).status, "closed")

    def test_not_on_your_own_account(self):
        for op, data in (("identity.person.lock", {}), ("identity.person.close", {}),
                         ("identity.person.update", {"display_name": "Me"})):
            with self.subTest(op=op), self.assertRaises(Forbidden) as caught:
                self.staff_call(op, {"id": str(self.staff.id), **data})
            self.assertEqual(caught.exception.code, "not_on_yourself")
