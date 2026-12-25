from contextlib import ExitStack
from datetime import timedelta

from django.utils import timezone

from siliconie.fundraising.infrastructure import models as m
from siliconie.kernel import Conflict, Invalid, NotFound, plugin, registry
from siliconie.kernel.models import Job
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification
from siliconie.payments.interface.providers import Provider, Started

from support import FundraisingTestCase


@plugin("till")
class Till(Provider):
    label = "Till"
    methods = ("mobile_money",)

    def __init__(self):
        self.answer = "succeeded"

    def collect(self, ctx, charge):
        return Started(provider_ref=f"t-{str(charge.id)[:8]}", status=self.answer)


class Layers(LayerTests):
    package = "siliconie.fundraising"


class Attacks(AttackTests):
    packages = ["fundraising"]


class CampaignTests(FundraisingTestCase):
    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.church = self.owner("Pastor")
        self.amina = self.person("Amina")
        self.join(self.amina, self.church)

    def manage(self, op, data=None):
        return self.call(f"fundraising.{op}", data, self.boss, self.church)

    def member(self, op, data=None, who=None):
        return self.call(f"fundraising.{op}", data, who or self.amina, self.church, audience="member")

    def live(self, **extra):
        c = self.manage("campaign.create", {"title": "New roof", "goal": "100000", "suggested": ["5000", "10000"],
                                            "milestones": [{"title": "Iron sheets", "amount": "60000"}], **extra})
        return self.manage("campaign.launch", {"id": c["id"]})

    def give(self, c, amount, who=None, **extra):
        return self.member("gift.give", {"campaign": c["id"], "amount": amount, "account": "+255712345678",
                                         **extra}, who)

    def test_gifts_add_up_to_the_goal_and_the_wall_names_only_those_who_agreed(self):
        c = self.live()
        self.assertEqual(c["suggested"], ["5000.00", "10000.00"])
        quiet = self.give(c, "40000")
        self.assertEqual((quiet["status"], quiet["public"]), ("received", False))
        self.give(c, "10000", public=True, message="Mungu awabariki")
        self.assertTrue(Notification.objects.filter(recipient_id=self.amina.id,
                                                    title__startswith="Thank you").exists())
        cash = self.manage("gift.record", {"campaign": c["id"], "amount": "50000", "way": "cash",
                                           "name": "Mzee Juma", "public": True})
        self.assertEqual(cash["status"], "received")
        shown = self.member("place.show", {"id": c["id"]})
        self.assertEqual((shown["raised"], shown["givers"], shown["progress"]), ("100000.00", 3, 100))
        self.assertEqual([w["name"] for w in shown["wall"]], ["Mzee Juma", "Amina", ""])
        self.assertEqual(shown["wall"][1]["message"], "Mungu awabariki")
        self.assertIsNone(shown["wall"][0]["amount"])  # amounts stay private unless the campaign shows them
        self.assertEqual(len(shown["my_gifts"]), 2)
        self.assertTrue(Notification.objects.filter(recipient_id=self.boss.id,
                                                    title__startswith="Goal reached").exists())
        with self.assertRaises(Conflict):
            self.manage("campaign.cancel", {"id": c["id"], "reason": "x"})

    def test_failed_payments_never_count_and_refunds_take_gifts_back_off_the_total(self):
        c = self.live(minimum="1000")
        with self.assertRaises(Invalid) as low:
            self.give(c, "500")
        self.assertEqual(low.exception.fields, {"amount": "below_minimum"})
        self.till.answer = "failed"
        failed = self.give(c, "5000")
        self.assertEqual(failed["status"], "failed")
        self.till.answer = "succeeded"
        kept = self.manage("gift.record", {"campaign": c["id"], "amount": "7000", "way": "bank", "name": "Shop",
                                           "reference": "TRX-1"})
        self.assertEqual(self.manage("campaign.show", {"id": c["id"]})["raised"], "7000.00")
        self.manage("gift.refund", {"id": kept["id"]})
        self.assertEqual(self.manage("campaign.show", {"id": c["id"]})["raised"], "0.00")
        listed = self.manage("gift.list", {"campaign": c["id"]})["items"]
        self.assertEqual(sorted(g["status"] for g in listed), ["failed", "refunded"])

    def test_givers_hear_updates_milestones_and_the_close_and_a_date_closes_it(self):
        c = self.live(ends_at=(timezone.now() + timedelta(days=30)).isoformat())
        self.give(c, "20000")
        Notification.objects.all().delete()
        self.manage("update.post", {"campaign": c["id"], "title": "Halfway", "body": "Thank you all."})
        stone = self.manage("campaign.show", {"id": c["id"]})["milestones"][0]
        self.manage("milestone.spend", {"id": stone["id"], "note": "Bought 120 sheets"})
        titles = list(Notification.objects.filter(recipient_id=self.amina.id).values_list("title", flat=True))
        self.assertTrue(any(t.startswith("News from") for t in titles))
        self.assertTrue(any(t.startswith("Your gift at work") for t in titles))
        with self.assertRaises(Conflict):
            self.manage("milestone.remove", {"id": stone["id"]})

        m.Campaign.objects.filter(id=c["id"]).update(ends_at=timezone.now())
        Job.objects.filter(operation="fundraising.campaign.close_due").update(
            run_at=timezone.now(), input={"id": c["id"], "ends_at": m.Campaign.objects.get(id=c["id"]).ends_at
                                          .isoformat()})
        self.settle()
        self.assertEqual(self.manage("campaign.show", {"id": c["id"]})["status"], "closed")
        self.assertTrue(Notification.objects.filter(recipient_id=self.amina.id, title__endswith="has closed")
                        .exists())
        with self.assertRaises(Conflict):
            self.give(c, "1000")

    def test_members_only_campaigns_stay_hidden_and_drafts_take_nothing(self):
        c = self.live()
        stranger = self.person("Stranger")
        with self.assertRaises(NotFound):
            self.member("place.show", {"id": c["id"]}, stranger)
        draft = self.manage("campaign.create", {"title": "Later", "goal": "1000"})
        with self.assertRaises(NotFound):
            self.give(draft, "1000")
        with self.assertRaises(Invalid) as goal:
            self.manage("campaign.launch", {"id": self.manage("campaign.create", {"title": "No goal"})["id"]})
        self.assertEqual(goal.exception.fields, {"goal": "set_a_goal"})
        gone = self.manage("campaign.cancel", {"id": draft["id"], "reason": "Not now"})
        self.assertEqual(gone["status"], "cancelled")

    def test_personal_data_takes_names_off_the_wall(self):
        c = self.live()
        self.give(c, "3000", public=True, message="For the children")
        from siliconie.fundraising.application import personal

        self.assertEqual(len(personal.export(None, self.amina.id)["gifts"]), 1)
        self.assertEqual(personal.erase(None, self.amina.id), 1)
        self.assertEqual(self.manage("campaign.show", {"id": c["id"]})["wall"][0], {
            "name": "", "message": "", "amount": None,
            "at": self.manage("campaign.show", {"id": c["id"]})["wall"][0]["at"]})


@plugin("givesback")
class GivesBack(Till):
    label = "Gives back"
    refunds = True

    def refund(self, ctx, refund):
        return Started(provider_ref=f"r-{str(refund.id)[:8]}", status="succeeded")

    def check(self, ctx, payment):
        from siliconie.payments.interface.providers import Outcome
        return Outcome(succeeded=True, id=payment.id)


class CallingOff(CampaignTests):
    def setUp(self):
        super().setUp()
        self.till = GivesBack()  # the same tests, with a provider that can give money back
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)

    def test_a_campaign_with_gifts_is_called_off_only_by_giving_them_back(self):
        c = self.live()
        online = self.give(c, "20000")
        cash = self.manage("gift.record", {"campaign": c["id"], "amount": "5000", "way": "cash", "name": "Mzee Juma"})
        with self.assertRaises(Conflict) as has:
            self.manage("campaign.cancel", {"id": c["id"], "reason": "The council said no"})
        self.assertEqual(has.exception.code, "campaign_has_gifts")
        off = self.manage("campaign.cancel", {"id": c["id"], "reason": "The council said no", "refund": True})
        self.assertEqual(off["status"], "cancelled")
        self.assertEqual((off["refunds"]["refunded"], off["refunds"]["refunded_amount"]), (1, "20000.00"))
        self.assertEqual([g["name"] for g in off["refunds"]["by_hand"]], ["Mzee Juma"])
        self.assertEqual(off["raised"], "5000.00")  # the cash still counts until it's handed back
        gifts = {g["id"]: g["status"] for g in self.manage("gift.list", {"campaign": c["id"]})["items"]}
        self.assertEqual((gifts[online["id"]], gifts[cash["id"]]), ("refunded", "received"))
        self.manage("gift.refund", {"id": cash["id"]})
        self.assertEqual(self.manage("campaign.show", {"id": c["id"]})["raised"], "0.00")
        self.assertTrue(Notification.objects.filter(recipient_id=self.amina.id,
                                                    title__endswith="was called off").exists())

    def test_a_gift_that_arrives_after_the_call_off_goes_back(self):
        c = self.live()
        self.till.answer = "sent"
        late = self.give(c, "8000")
        self.manage("campaign.cancel", {"id": c["id"], "reason": "Postponed", "refund": True})
        gift = m.Gift.objects.get(id=late["id"])
        from siliconie.kernel.isolation import system_context
        from siliconie.payments.interface import api as payments
        with self.captureOnCommitCallbacks(execute=True), system_context(self.church["id"]) as ctx:
            payments.check(ctx, gift.payment_id)  # the payer confirms after all
        self.settle()
        self.assertEqual(m.Gift.objects.get(id=late["id"]).status, "refunded")
        self.assertFalse(Notification.objects.filter(recipient_id=self.amina.id,
                                                     title__startswith="Thank you").exists())
