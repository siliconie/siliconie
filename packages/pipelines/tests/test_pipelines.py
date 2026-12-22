from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.test import SimpleTestCase
from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.pipelines.application import personal
from siliconie.pipelines.domain import entities as e
from siliconie.pipelines.domain import rules
from siliconie.pipelines.domain.errors import Rejected
from siliconie.pipelines.interface import api as pipelines

from support import PipelinesTestCase


class Layers(LayerTests):
    package = "siliconie.pipelines"


class Attacks(AttackTests):
    packages = ["pipelines"]


class Rules(SimpleTestCase):
    def test_amounts_and_stages(self):
        self.assertEqual(rules.amount("1500.50"), Decimal("1500.50"))
        for wrong in ("-1", "1.005", "abc", "NaN"):
            with self.assertRaises(Rejected):
                rules.amount(wrong)
        self.assertEqual(rules.stages(["New", {"name": "Won", "kind": "won"}])[1], ("Won", "won", 100, None))
        for wrong in ([], ["A", "a"], [{"name": "Won", "kind": "won"}]):
            with self.assertRaises(Rejected):
                rules.stages(wrong)

    def test_weighted_amount_follows_the_card_or_its_stage(self):
        stage = e.Stage(id=None, pipeline_id=None, name="Proposal", position=0, odds=50)
        card = e.Card(id=None, container_id=None, pipeline_id=None, stage_id=None, title="X", amount=Decimal(1000))
        self.assertEqual(rules.weighted(card, stage), Decimal("500.00"))
        card.odds = 90
        self.assertEqual(rules.weighted(card, stage), Decimal("900.00"))


class Base(PipelinesTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        self.asha = self.call("contacts.contact.create", {"name": "Asha Juma"}, self.boss, self.shop)
        self.sales = self.call("pipelines.pipeline.create", {"template": "sales", "currency": "tzs"}, self.boss,
                               self.shop)
        self.stage = {s["name"]: s["id"] for s in self.sales["stages"]}

    def act(self, operation, data, by=None):
        return self.call(f"pipelines.{operation}", data, by or self.boss, self.shop)

    def card(self, **data):
        return self.act("card.create", {"pipeline": self.sales["id"], "title": "Deal", **data})


class Boards(Base):
    def test_a_template_s_stages(self):
        self.assertEqual((self.sales["name"], self.sales["purpose"], self.sales["currency"]), ("Sales", "sales", "TZS"))
        self.assertEqual([(s["name"], s["kind"], s["odds"]) for s in self.sales["stages"]][-2:],
                         [("Won", "won", 100), ("Lost", "lost", 0)])
        own = self.act("pipeline.create", {"name": "Tenders", "stages": [
            {"name": "Found", "stale_days": 7}, {"name": "Bid", "odds": 30}, {"name": "Awarded", "kind": "won"}]})
        self.assertEqual([s["stale_days"] for s in own["stages"]], [7, None, None])
        for bad in ({"name": "X", "template": "party"}, {"name": "X", "stages": [{"name": "W", "kind": "won"}]},
                    {"name": "X", "template": "sales", "currency": "shillings"}):
            with self.assertRaises(Invalid):
                self.act("pipeline.create", bad)

    def test_changing_stages(self):
        added = self.act("stage.add", {"pipeline": self.sales["id"], "name": "Demo", "odds": 40, "position": 2})
        self.assertEqual([s["name"] for s in added["stages"]][:4], ["Lead in", "Qualified", "Demo", "Proposal"])
        moved = self.act("stage.update", {"id": self.stage["Lost"], "position": 0, "name": "Dropped"})
        self.assertEqual(moved["stages"][0]["name"], "Dropped")
        c = self.card(stage=self.stage["Qualified"])
        with self.assertRaises(Conflict):
            self.act("stage.update", {"id": self.stage["Qualified"], "kind": "won"})
        with self.assertRaises(Invalid):
            self.act("stage.remove", {"id": self.stage["Qualified"]})
        left = self.act("stage.remove", {"id": self.stage["Qualified"], "move_to": self.stage["Proposal"]})
        self.assertNotIn("Qualified", [s["name"] for s in left["stages"]])
        self.assertEqual(self.act("card.show", {"id": c["id"]})["stage_name"], "Proposal")


class Cards(Base):
    def test_a_deal_from_lead_in_to_won(self):
        c = self.card(title="Fleet of 5 vans", amount="25000000", close_on="2027-03-31", source="Referral",
                      subject_type="contact", subject_id=self.asha["id"])
        self.assertEqual((c["stage_name"], c["status"], c["odds"], c["weighted"], c["subject_title"], c["source"]),
                         ("Lead in", "open", 10, "2500000.00", "Asha Juma", "referral"))
        c = self.act("card.move", {"id": c["id"], "stage": self.stage["Proposal"]})
        self.assertEqual((c["odds"], c["weighted"]), (50, "12500000.00"))
        won = self.act("card.move", {"id": c["id"], "stage": self.stage["Won"]})
        self.assertEqual((won["status"], won["weighted"]), ("won", "25000000.00"))
        self.assertIsNotNone(won["closed_at"])
        shown = self.act("card.show", {"id": c["id"]})
        self.assertEqual([m["to"] for m in shown["moves"]],
                         [self.stage["Lead in"], self.stage["Proposal"], self.stage["Won"]])
        reopened = self.act("card.move", {"id": c["id"], "stage": self.stage["Negotiation"]})
        self.assertEqual((reopened["status"], reopened["closed_at"]), ("open", None))
        self.assertEqual([x["title"] for x in pipelines.of_subject("contact", self.asha["id"])], ["Fleet of 5 vans"])

    def test_lost_cards_say_why_and_order_within_a_stage(self):
        a, b, c = self.card(title="A"), self.card(title="B"), self.card(title="C")
        board = self.act("board.show", {"id": self.sales["id"]})
        self.assertEqual([x["title"] for x in board["stages"][0]["cards"]], ["C", "B", "A"])  # newest on top
        self.act("card.move", {"id": c["id"], "stage": self.stage["Lead in"], "after": a["id"]})
        board = self.act("board.show", {"id": self.sales["id"]})
        self.assertEqual([x["title"] for x in board["stages"][0]["cards"]], ["B", "A", "C"])
        lost = self.act("card.move", {"id": b["id"], "stage": self.stage["Lost"], "lost_reason": "Too expensive"})
        self.assertEqual((lost["status"], lost["lost_reason"], lost["weighted"]), ("lost", "Too expensive", "0.00"))

    def test_the_summary_and_stale_cards(self):
        self.act("stage.update", {"id": self.stage["Lead in"], "stale_days": 3})
        self.card(amount="1000")
        self.card(amount="3000", stage=self.stage["Proposal"])
        won = self.card(amount="500")
        self.act("card.move", {"id": won["id"], "stage": self.stage["Won"]})
        later = timezone.now() + timedelta(days=4)
        with mock.patch("siliconie.pipelines.interface.manage.now", lambda: later):
            summary = self.act("pipeline.summary", {"id": self.sales["id"]})
        first = summary["stages"][0]
        self.assertEqual((first["cards"], first["amount"], first["weighted"], first["stale"]),
                         (1, "1000.00", "100.00", 1))
        self.assertEqual((summary["open_amount"], summary["open_weighted"], summary["won"]),
                         ("4000.00", "1600.00", 1))

    def test_what_is_refused(self):
        other, other_shop = self.owner("Other")
        theirs = self.call("contacts.contact.create", {"name": "Theirs"}, other, other_shop)
        stranger = self.person("Stranger")
        for data in ({"title": ""}, {"amount": "-5"}, {"odds": 120}, {"close_on": "soon"},
                     {"stage": self.stage["Won"]}, {"owner": str(stranger.id)},
                     {"subject_type": "contact", "subject_id": theirs["id"]}):
            with self.assertRaises(Invalid, msg=data):
                self.card(**data)
        c = self.card(amount="10")
        with self.assertRaises(Conflict):
            self.act("pipeline.update", {"id": self.sales["id"], "currency": "USD"})
        with self.assertRaises(NotFound):
            self.call("pipelines.card.show", {"id": c["id"]}, other, other_shop)


class Promoting(Base):
    def test_a_lead_becomes_a_deal_about_the_same_contact(self):
        leads = self.act("pipeline.create", {"template": "leads"})
        lead = self.act("card.create", {"pipeline": leads["id"], "title": "Asha from the website",
                                        "subject_type": "contact", "subject_id": self.asha["id"],
                                        "source": "website"})
        out = self.act("card.promote", {"id": lead["id"], "pipeline": self.sales["id"], "title": "Asha: 2 vans",
                                        "amount": "8000000"})
        old, new = out["card"], out["promoted_to"]
        self.assertEqual((old["status"], old["stage_name"], old["went_to"]), ("won", "Converted", new["id"]))
        self.assertEqual((new["title"], new["stage_name"], new["came_from"], new["subject_id"], new["source"]),
                         ("Asha: 2 vans", "Lead in", lead["id"], self.asha["id"], "website"))
        with self.assertRaises(Conflict):
            self.act("card.move", {"id": lead["id"], "stage": leads["stages"][0]["id"]})


class Together(Base):
    def test_activities_about_a_card_and_contacts_merged(self):
        c = self.card(subject_type="contact", subject_id=self.asha["id"])
        call = self.call("activities.activity.create", {"kind": "call", "title": "Talk price", "subject_type": "card",
                                                        "subject_id": c["id"]}, self.boss, self.shop)
        self.assertEqual(call["subject_title"], "Deal")
        twin = self.call("contacts.contact.create", {"name": "A. Juma"}, self.boss, self.shop)
        moved = self.card(title="Twin's", subject_type="contact", subject_id=twin["id"])
        self.call("contacts.contact.merge", {"keep": self.asha["id"], "drop": twin["id"]}, self.boss, self.shop)
        self.assertEqual(self.act("card.show", {"id": moved["id"]})["subject_id"], self.asha["id"])
        listed = self.act("card.list", {"subject_type": "contact", "subject_id": self.asha["id"]})["items"]
        self.assertEqual({x["title"] for x in listed}, {"Deal", "Twin's"})

    def test_owners_are_told_and_only_staff_see_cards(self):
        clerk = self.person("Clerk")
        self.join(clerk, self.shop)
        with self.assertRaises(Forbidden):
            self.call("pipelines.pipeline.list", {}, clerk, self.shop)
        self.grant(clerk, "manager", self.shop)
        c = self.card(owner=str(clerk.id))
        self.assertTrue(Notification.objects.filter(type="pipelines.assigned", recipient_id=clerk.id).exists())
        mine = self.call("pipelines.card.list", {"pipeline": self.sales["id"], "mine": True}, clerk, self.shop)
        self.assertEqual([x["id"] for x in mine["items"]], [c["id"]])
        with self.assertRaises(Forbidden):  # managers move cards but do not set up pipelines
            self.call("pipelines.pipeline.create", {"template": "leads"}, clerk, self.shop)

    def test_a_person_s_data(self):
        c = self.card()
        with system_context(self.root.id) as ctx:
            self.assertEqual([x["title"] for x in personal.export(ctx, self.boss.id)["cards"]], ["Deal"])
            personal.erase(ctx, self.boss.id)
        kept = self.act("card.show", {"id": c["id"]})
        self.assertEqual((kept["owner"], kept["moves"][0]["by"]), (None, None))
