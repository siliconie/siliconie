from datetime import timedelta

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification
from siliconie.rewards.interface import api as rewards

from support import RewardsTestCase


class Layers(LayerTests):
    package = "siliconie.rewards"


class Attacks(AttackTests):
    packages = ["rewards"]


class Points(RewardsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        self.asha, self.juma = self.person("Asha"), self.person("Juma")
        for who in (self.asha, self.juma):
            self.join(who, self.shop)
        self.act("points.create", {"code": "stars", "name": "Stars", "transferable": True, "most": 1000})

    def act(self, operation, data, by=None):
        return self.call(f"rewards.{operation}", data, by or self.boss, self.shop)

    def me(self, operation, data, who):
        return self.call(f"rewards.mine.{operation}", data, who, self.shop, audience="member")

    def test_awards_happen_once_per_key_and_never_pass_the_most(self):
        place = self.id_of(self.shop)
        with self.captureOnCommitCallbacks(execute=True):
            ctx = self.ctx(self.boss, self.shop)
            first = rewards.award(ctx, place, self.asha.id, "stars", 50, "Order 1042", key="order:1042")
            again = rewards.award(ctx, place, self.asha.id, "stars", 50, "Order 1042", key="order:1042")
        self.settle()
        self.assertEqual((first["entry"], rewards.balance(place, self.asha.id, "stars")), (again["entry"], 50))
        self.assertTrue(Notification.objects.filter(recipient_id=self.asha.id, type="rewards.awarded").exists())
        with self.assertRaises(Conflict):
            self.act("award", {"person": str(self.asha.id), "points": "stars", "amount": 951})
        with self.assertRaises(Invalid):
            self.act("take", {"person": str(self.asha.id), "points": "stars", "amount": 10, "reason": " "})
        with self.assertRaises(Conflict):
            self.act("take", {"person": str(self.asha.id), "points": "stars", "amount": 51, "reason": "Mistake"})
        self.act("take", {"person": str(self.asha.id), "points": "stars", "amount": 20, "reason": "Mistake"})
        history = self.me("history", {}, self.asha)["items"]
        self.assertEqual([(x["kind"], x["amount"], x["balance"]) for x in history],
                         [("taken", -20, 30), ("awarded", 50, 50)])

    def test_spending_on_a_reward_with_stock_and_a_limit_and_cancelling(self):
        self.act("award", {"person": str(self.asha.id), "points": "stars", "amount": 300})
        tea = self.act("reward.create", {"points": "stars", "name": "Free tea", "price": 100, "stock": 2,
                                         "per_person": 1})
        later = self.act("reward.create", {"points": "stars", "name": "Later", "price": 10,
                                           "starts_at": (timezone.now() + timedelta(days=2)).isoformat()})
        shown = self.me("show", {}, self.asha)
        self.assertEqual((shown["balances"][0]["balance"], [r["name"] for r in shown["rewards"]]),
                         (300, ["Free tea"]))
        with self.assertRaises(Conflict):
            self.me("redeem", {"id": later["id"]}, self.asha)
        got = self.me("redeem", {"id": tea["id"]}, self.asha)
        with self.assertRaises(Conflict) as limit:
            self.me("redeem", {"id": tea["id"]}, self.asha)
        self.assertEqual(limit.exception.code, "reward_limit_reached")
        with self.assertRaises(Conflict):
            self.me("redeem", {"id": tea["id"]}, self.juma)  # no points
        with self.assertRaises(NotFound):
            self.me("cancel", {"id": got["id"]}, self.juma)
        self.me("cancel", {"id": got["id"]}, self.asha)
        self.assertEqual(self.me("show", {}, self.asha)["balances"][0]["balance"], 300)
        again = self.me("redeem", {"id": tea["id"]}, self.asha)
        self.act("redemption.give", {"id": again["id"]})
        self.assertTrue(Notification.objects.filter(recipient_id=self.asha.id, type="rewards.given").exists())
        with self.assertRaises(Conflict):
            self.me("cancel", {"id": again["id"]}, self.asha)
        self.assertEqual(self.act("reward.list", {})["items"][-1]["stock"], 1)

    def test_sending_points_where_allowed(self):
        self.act("award", {"person": str(self.asha.id), "points": "stars", "amount": 40})
        self.me("send", {"points": "stars", "to": str(self.juma.id), "amount": 15}, self.asha)
        balances = {b["person"]: b["balance"] for b in self.act("balance.list", {"points": "stars"})["items"]}
        self.assertEqual(balances, {str(self.asha.id): 25, str(self.juma.id): 15})
        with self.assertRaises(Invalid):
            self.me("send", {"points": "stars", "to": str(self.asha.id), "amount": 1}, self.asha)
        self.act("points.update", {"id": "stars", "transferable": False})
        with self.assertRaises(Conflict):
            self.me("send", {"points": "stars", "to": str(self.juma.id), "amount": 1}, self.asha)

    def test_members_cannot_give_themselves_points(self):
        with self.assertRaises(Forbidden):
            self.call("rewards.award", {"person": str(self.asha.id), "points": "stars", "amount": 5}, self.asha,
                      self.shop)
        with self.assertRaises(Conflict):
            self.act("points.create", {"code": "stars", "name": "Again"})
