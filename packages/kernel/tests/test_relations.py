from django.test import SimpleTestCase

from siliconie.kernel import ConfigurationError, Relation
from siliconie.kernel.packages import Manifest, install
from siliconie.kernel.relations import Relations


class Declarations(SimpleTestCase):
    def test_names_are_checked(self):
        with self.assertRaises(ConfigurationError):
            Relation("deal", "owner")
        with self.assertRaises(ConfigurationError):
            Relation("crm.deal", "Owner")

    def test_lookups(self):
        r = Relations()
        r.declare(Relation("crm.deal", "owner", ["crm.deal.update", "crm.deal.delete"]))
        r.declare(Relation("crm.deal", "collaborator", ["crm.deal.update"]))
        self.assertEqual(r.grants("crm.deal", "owner"), {"crm.deal.update", "crm.deal.delete"})
        self.assertEqual(r.grants("crm.deal", "viewer"), frozenset())
        self.assertEqual(set(r.of("crm.deal")), {"owner", "collaborator"})
        self.assertEqual(r.granting("crm.deal.update"), [("crm.deal", "collaborator"), ("crm.deal", "owner")])
        with self.assertRaises(ConfigurationError):
            r.declare(Relation("crm.deal", "owner"))

    def test_relations_that_come_down_from_a_parent(self):
        with self.assertRaises(ConfigurationError):
            Relation("crm.deal", "viewer", from_parent=["Viewer"])
        r = Relations()
        r.declare(Relation("crm.deal", "viewer", ["crm.deal.read"], from_parent=["viewer", "owner"]))
        r.declare(Relation("crm.deal", "owner", ["crm.deal.read"]))
        self.assertEqual(r.from_parent("crm.deal", "viewer"), {"viewer", "owner"})
        self.assertEqual(r.from_parent("crm.deal", "owner"), frozenset())
        self.assertTrue(r.inherits("crm.deal"))
        self.assertFalse(r.inherits("crm.stage"))
        r.forget("crm.deal", "viewer")
        self.assertFalse(r.inherits("crm.deal"))

    def test_a_manifest_may_only_relate_its_own_records_to_its_own_permissions(self):
        with self.assertRaises(ConfigurationError):
            install(Manifest("relx", "1.0", permissions=["relx.a"],
                             relations=[Relation("other.deal", "owner", ["relx.a"])]))
        with self.assertRaises(ConfigurationError):
            install(Manifest("rely", "1.0", permissions=["rely.a"],
                             relations=[Relation("rely.deal", "owner", ["rely.b"])]))
