from django.test import TestCase

from siliconie.kernel import ActorRef, Conflict, Forbidden, Invalid, NotFound, new_id, types
from siliconie.kernel.events import events
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.actor.conformance import ActorConformance
from siliconie.actor.interface import api


class Layers(LayerTests):
    package = "siliconie.actor"


class PersonConforms(ActorConformance, TestCase):
    subtype = "person"


class OrganisationConforms(ActorConformance, TestCase):
    subtype = "organisation"

    def data(self):
        return {"represents_kind": "container", "represents": str(new_id())}


class ServiceConforms(ActorConformance, TestCase):
    subtype = "service"


class Attacks(AttackTests):
    packages = ["actor"]


def made(kind, name="", **kw):
    with system_context():
        return api.create(kind, name, **kw)


class Types(TestCase):
    def test_the_kinds_are_the_concrete_types_below_actor(self):
        self.assertEqual(api.kinds(), ["organisation", "person", "service"])
        self.assertEqual(types.lineage("person"), ["person", "actor"])
        self.assertEqual(types.hooks("organisation"), ["actor.kind"])

    def test_actor_refs_take_the_installed_kinds_only(self):
        for kind in ("person", "organisation", "service", "system"):
            ActorRef(new_id(), kind)
        for kind in ("actor", "agent", "robot"):
            with self.assertRaises(ValueError):
                ActorRef(new_id(), kind)

    def test_kind_events_are_heard_as_actor_created(self):
        self.assertEqual(events.lineage("actor.person.created"), ["actor.person.created", "actor.created"])
        self.assertEqual(events.lineage("actor.organisation.created"),
                         ["actor.organisation.created", "actor.created"])


class Making(TestCase):
    def test_only_concrete_installed_kinds_can_be_made(self):
        for kind in ("actor", "agent", ""):
            with self.subTest(kind=kind), self.assertRaises(Invalid) as caught:
                made(kind, "X")
            self.assertEqual(caught.exception.fields, {"kind": "invalid"})

    def test_a_kind_refuses_data_it_does_not_know(self):
        with self.assertRaises(Invalid) as caught:
            made("person", "Asha", data={"colour": "blue"})
        self.assertEqual(caught.exception.fields, {"colour": "unknown_field"})
        with self.assertRaises(Invalid) as caught:
            made("organisation", "Acme", data={"represents_kind": "container"})
        self.assertEqual(caught.exception.fields, {"represents": "invalid"})

    def test_handles_are_checked_and_shared(self):
        with self.assertRaises(Invalid) as caught:
            made("person", "Asha", handle="admin")
        self.assertEqual(caught.exception.fields, {"handle": "reserved"})
        asha = made("person", "Asha", handle="Asha")
        self.assertEqual(asha.handle, "asha")
        self.assertFalse(api.handle_available("@ASHA"))
        with self.assertRaises(Conflict) as caught:
            made("organisation", "Asha Ltd", handle="asha")
        self.assertEqual(caught.exception.code, "handle_taken")
        with system_context():
            self.assertIsNone(api.update(asha.id, handle="").handle)
        self.assertTrue(api.handle_available("asha"))

    def test_an_id_is_used_once(self):
        asha = made("person", "Asha")
        with self.assertRaises(Conflict) as caught:
            made("service", "Bot", actor_id=asha.id)
        self.assertEqual(caught.exception.code, "actor_exists")

    def test_a_thing_is_represented_once(self):
        place = str(new_id())
        with system_context():
            first = api.represent("container", place, "Acme")
            again = api.represent("container", place, "Acme again")
        self.assertEqual((again.id, again.display_name), (first.id, "Acme"))
        self.assertEqual((first.kind, first.represents_kind, first.represents), ("organisation", "container", place))
        self.assertEqual(api.represented("container", place).id, first.id)
        self.assertIsNone(api.represented("container", str(new_id())))
        self.assertEqual(api.details(first.id), {"represents_kind": "container", "represents": place})
        self.assertFalse(api.can_sign_in(first.id))

    def test_summaries_come_in_batches(self):
        a, b = made("person", "A"), made("organisation", "B")
        self.assertEqual(set(api.actors([a.id, b.id, new_id()])), {a.id, b.id})
        with self.assertRaises(ValueError):
            api.actors(new_id() for _ in range(501))

    def test_a_closed_actor_is_not_archived(self):
        a = made("person", "A", status="closed")
        with system_context(), self.assertRaises(Conflict):
            api.archive(a.id)


class Operations(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.org = self.directory.add()
        self.token, self.me = self.auth.issue()
        self.asha = made("person", "Asha Juma", handle="asha")
        self.acme = made("organisation", "Acme", handle="acme_tz",
                         data={"represents_kind": "container", "represents": str(self.org.id)})

    def grant(self, *permissions):
        for p in permissions:
            self.grants.grant(self.me, p, self.org)

    def test_show_any_kind(self):
        self.grant("actor.read")
        out = self.call("actor.show", {"id": str(self.acme.id)}, token=self.token, container=self.org).data
        self.assertEqual((out["kind"], out["handle"], out["active"]), ("organisation", "acme_tz", True))
        self.assertEqual(out["details"]["represents"], str(self.org.id))
        self.assertNotIn("status", out)
        with self.assertRaises(NotFound):
            self.call("actor.show", {"id": str(new_id())}, token=self.token, container=self.org)

    def test_search_by_handle_and_name(self):
        self.grant("actor.read")
        made("person", "Acmeist")

        def names(**data):
            got = self.call("actor.search", data, token=self.token, container=self.org).data
            return [i["display_name"] for i in got["items"]]

        self.assertEqual(names(text="@acm"), ["Acme", "Acmeist"])  # the handle first, then names
        self.assertEqual(names(text="acm", kinds=["person"]), ["Acmeist"])
        self.assertEqual(names(text="juma"), ["Asha Juma"])
        with system_context():
            api.archive(self.asha.id)
        self.assertEqual(names(text="juma"), [])
        for bad in ({"text": "a"}, {"text": "acme", "kinds": ["actor"]}, {"text": "acme", "limit": 0}):
            with self.subTest(bad=bad), self.assertRaises(Invalid):
                self.call("actor.search", bad, token=self.token, container=self.org)

    def test_staff_list_archive_and_restore(self):
        with self.assertRaises(Forbidden):
            self.call("actor.list", {}, token=self.token, container=self.org)
        self.grant("actor.list", "actor.manage")
        listed = self.call("actor.list", {"kind": "person"}, token=self.token, container=self.org).data
        self.assertEqual([i["id"] for i in listed["items"]], [str(self.asha.id)])
        self.assertEqual(listed["items"][0]["status"], "active")
        out = self.call("actor.archive", {"id": str(self.asha.id)}, token=self.token, container=self.org).data
        self.assertEqual((out["status"], out["active"]), ("archived", False))
        listed = self.call("actor.list", {"status": "archived"}, token=self.token, container=self.org).data
        self.assertEqual([i["id"] for i in listed["items"]], [str(self.asha.id)])
        out = self.call("actor.restore", {"id": str(self.asha.id)}, token=self.token, container=self.org).data
        self.assertEqual(out["status"], "active")
        with self.assertRaises(Invalid):
            self.call("actor.list", {"kind": "robot"}, token=self.token, container=self.org)


class ForKindPackages(TestCase):
    """What the package that keeps a kind (identity, for people) uses to keep the base in step."""

    def test_sync_changes_only_what_differs(self):
        from siliconie.kernel.models import OutboxEvent

        a = made("person", "Asha")
        with system_context():
            api.sync(a.id, display_name="Asha", status="active")
            self.assertFalse(OutboxEvent.objects.filter(name="actor.changed").exists())
            out = api.sync(a.id, display_name="Asha K", status="locked")
        self.assertEqual((out.display_name, out.status, out.active), ("Asha K", "locked", False))
        self.assertEqual(OutboxEvent.objects.filter(name="actor.changed").count(), 1)
        with system_context(), self.assertRaises(Invalid):
            api.sync(a.id, status="sleeping")

    def test_handles_are_claimed_and_released(self):
        a, b = made("person", "A"), made("service", "B")
        with system_context():
            self.assertTrue(api.claim_handle(a.id, "same"))
            self.assertFalse(api.claim_handle(b.id, "same"))
            self.assertTrue(api.claim_handle(a.id, "same"))
            with self.assertRaises(Invalid):
                api.claim_handle(b.id, "x")
            api.release_handle(a.id)
        self.assertEqual(api.handles([a.id, b.id]), {})

    def test_matching_finds_ids_in_any_status(self):
        a = made("person", "Asha Juma", handle="asha", status="closed")
        made("organisation", "Juma Traders")
        self.assertEqual(list(api.matching("person", text="juma")), [a.id])
        self.assertEqual(list(api.matching("person", text="@ash")), [a.id])
        self.assertEqual(list(api.matching("person", status="closed")), [a.id])
        self.assertEqual(len(list(api.matching(text="juma"))), 2)
