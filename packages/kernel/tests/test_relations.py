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

    def test_a_manifest_may_only_relate_its_own_records_to_its_own_permissions(self):
        with self.assertRaises(ConfigurationError):
            install(Manifest("relx", "1.0", permissions=["relx.a"], relations=[Relation("other.deal", "owner", ["relx.a"])]))
        with self.assertRaises(ConfigurationError):
            install(Manifest("rely", "1.0", permissions=["rely.a"], relations=[Relation("rely.deal", "owner", ["rely.b"])]))
