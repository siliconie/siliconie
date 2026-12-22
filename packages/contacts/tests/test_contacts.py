from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import OutboxEvent
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.contacts.application import personal
from siliconie.contacts.domain import rules
from siliconie.contacts.domain.errors import Rejected
from siliconie.contacts.interface import api as contacts

from support import ContactsTestCase


class Layers(LayerTests):
    package = "siliconie.contacts"


class Attacks(AttackTests):
    packages = ["contacts"]


class Rules(SimpleTestCase):
    def test_phone_numbers_are_kept_one_way(self):
        self.assertEqual(rules.phone("+255 712 345 678"), "+255712345678")
        self.assertEqual(rules.phone("255712345678"), "+255712345678")
        self.assertEqual(rules.phone("0712-345-678", "255"), "+255712345678")
        self.assertEqual(rules.phone("00255712345678"), "+255712345678")
        for wrong in ("0712345678", "hello", "+12"):
            with self.assertRaises(Rejected):
                rules.phone(wrong)

    def test_addresses_and_tags_are_cleaned_and_counted(self):
        self.assertEqual(rules.emails(["Asha@Example.com", "asha@example.com", ""]), ["asha@example.com"])
        self.assertEqual(rules.tags(["VIP", "vip", "  Big   Buyer "]), ["vip", "big buyer"])
        for wrong in (["not an address"], [f"a{i}@example.com" for i in range(6)]):
            with self.assertRaises(Rejected):
                rules.emails(wrong)
        with self.assertRaises(Rejected):
            rules.tags(["#nope!"])
        with self.assertRaises(Rejected):
            rules.website("example.com")


class Base(ContactsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")

    def add(self, data, by=None, place=None):
        return self.call("contacts.contact.create", data, by or self.boss, place or self.shop)

    def list(self, by=None, place=None, **filters):
        return self.call("contacts.contact.list", filters, by or self.boss, place or self.shop)["items"]


class Keeping(Base):
    def test_a_person_who_works_for_an_organisation(self):
        acme = self.add({"kind": "organisation", "name": "Acme Ltd", "website": "https://acme.example"})
        asha = self.add({"name": "Asha Juma", "title": "Buyer", "organisation": acme["id"],
                         "emails": ["ASHA@acme.example"], "phones": ["+255 712 345 678"], "tags": ["VIP"],
                         "owner": str(self.boss.id)})
        self.assertEqual((asha["organisation_name"], asha["emails"], asha["phones"], asha["tags"], asha["owner_name"]),
                         ("Acme Ltd", ["asha@acme.example"], ["+255712345678"], ["vip"], "Boss"))
        shown = self.call("contacts.contact.show", {"id": acme["id"]}, self.boss, self.shop)
        self.assertEqual([p["name"] for p in shown["people"]], ["Asha Juma"])
        changed = self.call("contacts.contact.update", {"id": asha["id"], "title": "Head buyer", "tags": []},
                            self.boss, self.shop)
        self.assertEqual((changed["title"], changed["tags"], changed["emails"]),
                         ("Head buyer", [], ["asha@acme.example"]))
        self.assertTrue(OutboxEvent.objects.filter(name="contacts.contact.created").exists())

    def test_local_numbers_need_the_calling_code(self):
        with self.assertRaises(Invalid):
            self.add({"name": "Juma", "phones": ["0712 345 678"]})
        self.call("kernel.settings.set", {"key": "contacts.calling_code", "value": "255"}, self.boss, self.shop)
        self.assertEqual(self.add({"name": "Juma", "phones": ["0712 345 678"]})["phones"], ["+255712345678"])

    def test_what_is_refused(self):
        org = self.add({"kind": "organisation", "name": "Acme"})
        stranger = self.person("Stranger")
        for data in ({"name": ""}, {"name": "X", "kind": "robot"}, {"name": "X", "emails": ["nope"]},
                     {"kind": "organisation", "name": "Y", "organisation": org["id"]},
                     {"name": "X", "owner": str(stranger.id)}):
            with self.assertRaises(Invalid):
                self.add(data)

    def test_finding_by_name_address_number_and_tag(self):
        self.add({"name": "Asha Juma", "emails": ["asha@example.com"], "tags": ["vip"]})
        self.add({"name": "Baraka Mosi", "phones": ["+255754000111"]})
        self.add({"kind": "organisation", "name": "Juma Traders"})
        self.assertEqual({c["name"] for c in self.list(text="juma")}, {"Asha Juma", "Juma Traders"})
        self.assertEqual([c["name"] for c in self.list(text="754000")], ["Baraka Mosi"])
        self.assertEqual([c["name"] for c in self.list(text="asha@example")], ["Asha Juma"])
        self.assertEqual([c["name"] for c in self.list(tag="vip")], ["Asha Juma"])
        self.assertEqual([c["name"] for c in self.list(kind="organisation")], ["Juma Traders"])
        tags = self.call("contacts.tag.list", {}, self.boss, self.shop)["items"]
        self.assertEqual(tags, [{"tag": "vip", "count": 1}])

    def test_archived_contacts_leave_the_list_but_still_read(self):
        c = self.add({"name": "Asha"})
        self.call("contacts.contact.archive", {"id": c["id"]}, self.boss, self.shop)
        self.assertEqual(self.list(), [])
        self.assertEqual([x["name"] for x in self.list(archived=True)], ["Asha"])
        self.assertTrue(self.call("contacts.contact.show", {"id": c["id"]}, self.boss, self.shop)["archived"])
        self.call("contacts.contact.archive", {"id": c["id"], "archived": False}, self.boss, self.shop)
        self.assertEqual(len(self.list()), 1)


class Duplicates(Base):
    def test_a_likely_duplicate_is_named_and_merged(self):
        acme = self.add({"kind": "organisation", "name": "Acme"})
        first = self.add({"name": "Asha Juma", "emails": ["asha@example.com"], "tags": ["vip"]})
        second = self.add({"name": "A. Juma", "emails": ["asha@example.com"], "phones": ["+255712345678"],
                           "organisation": acme["id"], "title": "Buyer"})
        self.assertEqual([d["id"] for d in second["duplicates"]], [first["id"]])
        kept = self.call("contacts.contact.merge", {"keep": first["id"], "drop": second["id"]}, self.boss, self.shop)
        self.assertEqual((kept["phones"], kept["tags"], kept["title"], kept["organisation"]),
                         (["+255712345678"], ["vip"], "Buyer", acme["id"]))
        gone = self.call("contacts.contact.show", {"id": second["id"]}, self.boss, self.shop)
        self.assertEqual((gone["merged_into"], gone["archived"]), (first["id"], True))
        self.assertEqual([c["name"] for c in self.list()], ["Acme", "Asha Juma"])
        self.assertTrue(OutboxEvent.objects.filter(name="contacts.contact.merged").exists())
        with self.assertRaises(Conflict):
            self.call("contacts.contact.update", {"id": second["id"], "name": "Again"}, self.boss, self.shop)

    def test_what_cannot_be_merged(self):
        a = self.add({"name": "Asha"})
        org = self.add({"kind": "organisation", "name": "Acme"})
        for keep, drop in ((a, a), (a, org)):
            with self.assertRaises(Conflict):
                self.call("contacts.contact.merge", {"keep": keep["id"], "drop": drop["id"]}, self.boss, self.shop)

    def test_merging_an_organisation_moves_its_people(self):
        one = self.add({"kind": "organisation", "name": "Acme"})
        two = self.add({"kind": "organisation", "name": "ACME"})
        self.assertEqual([d["id"] for d in two["duplicates"]], [one["id"]])  # the same name in any case
        asha = self.add({"name": "Asha", "organisation": two["id"]})
        self.call("contacts.contact.merge", {"keep": one["id"], "drop": two["id"]}, self.boss, self.shop)
        moved = self.call("contacts.contact.show", {"id": asha["id"]}, self.boss, self.shop)
        self.assertEqual(moved["organisation"], one["id"])


class Accounts(Base):
    def test_an_account_is_linked_once_and_its_data_goes_with_it(self):
        asha = self.person("Asha")
        c = self.add({"name": "Asha", "person": str(asha.id), "emails": ["asha@example.com"]})
        with self.assertRaises(Conflict):
            self.add({"name": "Asha again", "person": str(asha.id)})
        with system_context(self.root.id) as ctx:
            found = personal.export(ctx, asha.id)
            self.assertEqual(found["contacts"][0]["emails"], ["asha@example.com"])
            self.assertEqual(personal.erase(ctx, asha.id), 1)
        kept = self.call("contacts.contact.show", {"id": c["id"]}, self.boss, self.shop)
        self.assertEqual((kept["person"], kept["name"]), (None, "Asha"))


class Privacy(Base):
    def test_only_the_place_and_its_staff_see_its_contacts(self):
        c = self.add({"name": "Asha"})
        other, other_shop = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("contacts.contact.show", {"id": c["id"]}, other, other_shop)
        self.assertEqual(self.list(other, other_shop), [])
        clerk = self.person("Clerk")
        self.join(clerk, self.shop)
        with self.assertRaises(Forbidden):
            self.list(clerk)
        self.grant(clerk, "manager", self.shop)
        self.assertEqual(len(self.list(clerk)), 1)


class ForPackages(Base):
    def test_ensure_finds_by_address_or_keeps_a_new_one(self):
        with system_context(self.id_of(self.shop)) as ctx:
            made = contacts.ensure(ctx, name="Asha", email="asha@example.com")
            again = contacts.ensure(ctx, name="Someone", email="ASHA@example.com")
            other = contacts.ensure(ctx, name="Baraka", phone="+255754000111")
        self.assertEqual(made["id"], again["id"])
        self.assertNotEqual(made["id"], other["id"])
        self.assertTrue(contacts.in_place(made["id"], self.id_of(self.shop)))
        self.assertFalse(contacts.in_place(made["id"], self.root.id))
        self.assertEqual(contacts.summaries([made["id"]])[made["id"]]["name"], "Asha")
