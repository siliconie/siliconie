from uuid import uuid4

from siliconie.kernel import ActorRef, Conflict, Invalid
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import OutboxEvent

from siliconie.identity.interface import api as identity
from siliconie.actor.interface import api as actors
from support import IdentityTestCase


class Handles(IdentityTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.person()
        self.token = self.sign_in()["token"]

    def test_taking_changing_and_dropping_a_handle(self):
        me = self.call("identity.me.update", {"handle": "@Asha.K"}, token=self.token)
        self.assertEqual(me["handle"], "asha.k")
        self.assertEqual(self.call("identity.me.update", {"handle": "asha_k"}, token=self.token)["handle"], "asha_k")
        self.assertEqual(len(actors.handles([self.p.id])), 1)
        self.assertIsNone(self.call("identity.me.update", {"handle": ""}, token=self.token)["handle"])
        self.assertEqual(actors.handles([self.p.id]), {})
        self.assertTrue(OutboxEvent.objects.filter(name="identity.profile.changed").exists())

    def test_one_namespace_for_everyone(self):
        self.call("identity.me.update", {"handle": "neema"}, token=self.token)
        self.person("other@example.com")
        other = self.sign_in("other@example.com")["token"]
        with self.assertRaises(Conflict) as caught:
            self.call("identity.me.update", {"handle": "NEEMA"}, token=other)
        self.assertEqual(caught.exception.code, "handle_taken")
        self.assertEqual(self.call("identity.handle.available", {"handle": "neema"}, token=other)["available"],
                         False)
        with system_context():
            org = identity.represent("container", "c-1", "Neema Traders")
            with self.assertRaises(Conflict):
                identity.update_represented(org.id, handle="neema")

    def test_invalid_and_reserved_handles(self):
        for handle, code in (("ab", "invalid"), ("a..b", "invalid"), ("-asha", "invalid"), ("admin", "reserved")):
            with self.assertRaises(Invalid) as caught:
                self.call("identity.me.update", {"handle": handle}, token=self.token)
            self.assertEqual(caught.exception.fields, {"handle": code})

    def test_closing_releases_the_handle_and_avatar(self):
        avatar = str(uuid4())
        self.call("identity.me.update", {"handle": "asha"}, token=self.token)
        self.assertEqual(self.call("identity.me.avatar", {"file": avatar}, token=self.token)["avatar"], avatar)
        self.call("identity.account.close", token=self.token)
        self.assertIsNone(actors.actor(self.p.id).avatar)
        self.assertEqual(actors.handles([self.p.id]), {})

    def test_platform_staff_find_a_handle(self):
        self.call("identity.me.update", {"handle": "asha"}, token=self.token)
        staff = ActorRef(self.p.id, "person", assurance=2)
        self.grants.grant(staff, "identity.person.read", self.root)
        from siliconie.identity.models import Session

        Session.objects.update(assurance=2)
        found = self.call("identity.handle.find", {"handle": "@ASHA"}, token=self.token, audience="platform",
                          container=self.root)
        self.assertEqual((found["kind"], found["id"]), ("person", str(self.p.id)))


class RepresentedActors(IdentityTestCase):
    def test_representing_is_idempotent_and_announced(self):
        with system_context():
            first = identity.represent("container", "c-1", "Neema Traders")
            again = identity.represent("container", "c-1", "Another name")
        self.assertEqual(first.id, again.id)
        self.assertEqual((again.kind, again.display_name, again.represents), ("container", "Neema Traders", "c-1"))
        self.assertEqual(OutboxEvent.objects.filter(name="identity.actor.represented").count(), 1)

    def test_updating_and_looking_up(self):
        avatar = uuid4()
        with system_context():
            org = identity.represent("container", "c-1", "Neema Traders")
            changed = identity.update_represented(org.id, display_name="Neema Ltd", handle="neema", avatar=avatar,
                                                  archived=True)
            self.assertEqual((changed.display_name, changed.handle, changed.avatar, changed.active),
                             ("Neema Ltd", "neema", avatar, False))
            self.assertEqual(identity.holder_of("neema").id, org.id)
            self.assertEqual(identity.represented("container", "c-1").id, org.id)
            self.assertIsNone(identity.represented("container", "c-2"))
            with self.assertRaises(Invalid):
                identity.represent("Container!", "c-3", "Bad kind")

    def test_batch_lookup_of_people_and_represented_actors(self):
        p = self.person()
        with system_context():
            org = identity.represent("container", "c-1", "Neema Traders")
        found = identity.actors([p.id, org.id, uuid4()])
        self.assertEqual({k: v.kind for k, v in found.items()}, {p.id: "person", org.id: "container"})
        self.assertEqual(found[p.id].display_name, "Asha")
        with self.assertRaises(ValueError):
            identity.actors(uuid4() for _ in range(501))
