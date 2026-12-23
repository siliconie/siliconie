from contextlib import ExitStack
from decimal import Decimal

from django.test import SimpleTestCase

from siliconie.kernel import Forbidden, Invalid, NotFound, TypeSpec, registry, types
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification
from siliconie.ratings.domain import entities as e
from siliconie.ratings.domain import rules
from siliconie.ratings.interface import api as ratings
from siliconie.ratings.interface.api import About, Subject

from support import RatingsTestCase

ITEM = "test.item"


class Items(Subject):
    type = ITEM
    label = "Items"

    def __init__(self):
        self.items, self.buyers = {}, set()

    def describe(self, ctx, subject_id):
        found = self.items.get(subject_id)
        return About(title=found[1]) if found and found[0] == ctx.container.id else None

    def may_rate(self, ctx, subject_id, person):
        return person in self.buyers


class Layers(LayerTests):
    package = "siliconie.ratings"


class Attacks(AttackTests):
    packages = ["ratings"]


class Rules(SimpleTestCase):
    def test_totals_leave_hidden_ones_out(self):
        from uuid import uuid4
        rs = [e.Rating(id=uuid4(), container_id=uuid4(), type="t", subject_id="1", person_id=uuid4(), score=s,
                       criteria={"taste": s}, hidden=h) for s, h in ((5, False), (4, False), (1, True), (4, False))]
        got = rules.stats(rs)
        self.assertEqual((got["count"], got["average"], got["stars"], got["criteria"]),
                         (3, Decimal("4.3"), [0, 0, 0, 2, 1], {"taste": Decimal("4.3")}))


class Rating(RatingsTestCase):
    def setUp(self):
        super().setUp()
        self.items = Items()
        stack = ExitStack()
        stack.enter_context(types.use("test", TypeSpec(ITEM), implements={ITEM: ["ratings.subject"]}))
        stack.enter_context(registry.use("ratings.subject", self.items))
        self.addCleanup(stack.close)
        self.boss, self.shop = self.owner("Boss")
        self.other, self.elsewhere = self.owner("Other")
        self.asha, self.juma = self.person("Asha"), self.person("Juma")
        for who in (self.asha, self.juma):
            self.join(who, self.shop)
        self.items.items["tea"] = (self.id_of(self.shop), "Tea")
        self.items.buyers |= {self.asha.id, self.juma.id}

    def me(self, operation, data, who):
        return self.call(f"ratings.{operation}", data, who, self.shop, audience="member")

    def test_rating_changing_replying_and_hiding(self):
        first = self.me("rate", {"type": ITEM, "subject": "tea", "score": 3, "text": "Too sweet"}, self.asha)
        again = self.me("rate", {"type": ITEM, "subject": "tea", "score": 4, "criteria": {"taste": 4}}, self.asha)
        self.assertEqual((first["id"], again["score"], again["text"]), (again["id"], 4, ""))
        bad = self.me("rate", {"type": ITEM, "subject": "tea", "score": 1, "text": "Spam spam"}, self.juma)
        shown = self.me("subject.show", {"type": ITEM, "subject": "tea"}, self.asha)
        self.assertEqual((shown["title"], shown["count"], shown["average"], shown["mine"]["score"]),
                         ("Tea", 2, "2.5", 4))
        with self.assertRaises(Invalid):
            self.call("ratings.hide", {"id": bad["id"], "reason": "no"}, self.boss, self.shop)
        self.call("ratings.hide", {"id": bad["id"], "reason": "Not about the tea"}, self.boss, self.shop)
        self.assertEqual(ratings.stats(ITEM, "tea")["count"], 1)
        listed = self.me("subject.list", {"type": ITEM, "subject": "tea"}, self.juma)["items"]
        self.assertEqual([x["score"] for x in listed], [4])
        self.call("ratings.reply", {"id": again["id"], "reply": "Thank you!"}, self.boss, self.shop)
        self.assertTrue(Notification.objects.filter(recipient_id=self.asha.id, type="ratings.reply").exists())
        self.me("withdraw", {"id": again["id"]}, self.asha)
        self.assertEqual(ratings.stats(ITEM, "tea")["count"], 0)

    def test_only_those_allowed_and_only_real_things(self):
        stranger = self.person("Neema")
        self.join(stranger, self.shop)
        with self.assertRaises(Forbidden):
            self.me("rate", {"type": ITEM, "subject": "tea", "score": 5}, stranger)
        with self.assertRaises(NotFound):
            self.me("rate", {"type": ITEM, "subject": "coffee", "score": 5}, self.asha)
        with self.assertRaises(NotFound):
            self.me("rate", {"type": "test.nothing", "subject": "tea", "score": 5}, self.asha)
        with self.assertRaises(Invalid):
            self.me("rate", {"type": ITEM, "subject": "tea", "score": 6}, self.asha)
        mine = self.me("rate", {"type": ITEM, "subject": "tea", "score": 5}, self.asha)
        with self.assertRaises(NotFound):
            self.me("withdraw", {"id": mine["id"]}, self.juma)
        with self.assertRaises(NotFound):
            self.call("ratings.hide", {"id": mine["id"], "reason": "Not fair at all"}, self.other, self.elsewhere)
        with self.assertRaises(Forbidden):
            self.call("ratings.reply", {"id": mine["id"], "reply": "x"}, self.juma, self.shop)
