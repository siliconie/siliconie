from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from siliconie.kernel import Conflict, Invalid, NotFound, plugin, registry
from siliconie.kernel.testing import LayerTests

from siliconie.payments.interface.providers import Provider, Started
from siliconie.subscriptions.domain import entities as e
from siliconie.subscriptions.domain import rules
from siliconie.subscriptions.infrastructure.models import Subscription as SubRow
from support import SubscriptionsTestCase

RENEW = "subscriptions.subscription.renew"


@plugin("till")
class Till(Provider):
    """A provider whose payer confirms at once, or whose answer comes later."""

    label = "Till"
    methods = ("mobile_money",)

    def __init__(self):
        self.answer, self.charges = "succeeded", []

    def collect(self, ctx, charge):
        self.charges.append(charge)
        return Started(provider_ref=f"t-{charge.id[:8]}", status=self.answer)


class Base(SubscriptionsTestCase):
    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.asha, self.asha_token = self.person("Asha")

    def manage(self, operation, data=None):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def mine(self, operation, data=None, token=None):
        return self.call(operation, data, token=token or self.asha_token)

    def set(self, key, value):
        self.as_system("kernel.settings.set", {"key": key, "value": value}, container=self.org["id"])

    def plan(self, code="basic", price="10000", **extra):
        return self.manage("subscriptions.plan.create", {"code": code, "name": code.title(), "price": price,
                                                         "visibility": "public", **extra})

    def subscribe(self, plan, token=None, **extra):
        return self.mine("subscriptions.subscribe", {"plan": plan["id"], "phone": "0754000111", **extra}, token)

    def due_now(self, subscription_id):
        """Move a subscription's paid period into the past, and run its renewal job."""
        past = datetime.now(timezone.utc) - timedelta(minutes=5)
        SubRow.objects.filter(id=subscription_id).update(period_end=past, next_billing_at=past)
        return self.as_system(RENEW, {"id": str(subscription_id)}, container=self.org["id"])["outcome"]

    def credit(self, token=None):
        rows = self.mine("subscriptions.mine", token=token)["credit"]
        return rows[0]["balance"] if rows else "0.00"


class Layers(LayerTests):
    package = "siliconie.subscriptions"


class Plans(Base):
    def test_a_plan_has_its_parameters_and_its_code_is_unique_in_its_place(self):
        cat = self.manage("subscriptions.category.create", {"code": "membership", "name": "Membership"})
        plan = self.plan(category=cat["id"], labels=["recommended"], features=["5 templates"], kind="gateway_api")
        self.assertEqual((plan["price"], plan["currency"], plan["interval"], plan["category"], plan["labels"]),
                         ("10000.00", "TZS", "month", cat["id"], ["recommended"]))
        self.manage("subscriptions.parameter.add", {"plan": plan["id"], "key": "api_calls", "name": "API calls",
                                                    "limit": 3, "reset": "period"})
        shown = self.manage("subscriptions.plan.show", {"id": plan["id"]})
        self.assertEqual(shown["parameters"][0]["key"], "api_calls")
        with self.assertRaises(Conflict) as caught:
            self.plan()
        self.assertEqual(caught.exception.code, "plan_code_taken")
        for bad in ({"price": "-1"}, {"labels": ["shiny"]}, {"interval": "hour"}, {"every": 13}):
            with self.assertRaises(Invalid):
                self.plan(code="other", **bad)
        with self.assertRaises(Invalid) as caught:
            self.manage("subscriptions.parameter.add", {"plan": plan["id"], "key": "seats", "name": "Seats",
                                                        "value_type": "boolean", "limit": 3})
        self.assertEqual(caught.exception.fields, {"limit": "invalid_limit"})

    def test_people_see_public_plans_and_only_members_see_members_plans(self):
        self.plan("open")
        self.plan("inner", visibility="members")
        anyone = self.call("subscriptions.public.plans", {"place": self.org["id"]})
        self.assertEqual([p["code"] for p in anyone["plans"]], ["open"])
        seen = self.mine("subscriptions.catalog.show", {"place": self.org["id"]})
        self.assertEqual([p["code"] for p in seen["plans"]], ["open"])
        boss_sees = self.call("subscriptions.catalog.show", {"place": self.org["id"]}, token=self.boss_token)
        self.assertEqual(sorted(p["code"] for p in boss_sees["plans"]), ["inner", "open"])
        inner = next(p for p in boss_sees["plans"] if p["code"] == "inner")
        with self.assertRaises(NotFound):
            self.subscribe(inner)

    def test_periods_follow_the_calendar(self):
        plan = e.Plan(id=None, container_id=None, code="m", name="M", price=Decimal("1"), currency="TZS")
        start = datetime(2027, 1, 31, 9, tzinfo=timezone.utc)
        self.assertEqual(rules.period_after(plan, start), datetime(2027, 2, 28, 9, tzinfo=timezone.utc))
        plan.interval, plan.every = "year", 1
        leap = datetime(2028, 2, 29, tzinfo=timezone.utc)
        self.assertEqual(rules.period_after(plan, leap), datetime(2029, 2, 28, tzinfo=timezone.utc))
        plan.interval, plan.every = "week", 2
        self.assertEqual(rules.period_after(plan, start), start + timedelta(days=14))
        plan.interval, plan.every = "day", 1
        self.assertEqual(rules.period_after(plan, start), start + timedelta(days=1))
        self.assertEqual(rules.monthly(plan), Decimal("30.42"))

    def test_a_failed_charge_of_a_plan_in_days_is_tried_again_within_its_period(self):
        plan = e.Plan(id=None, container_id=None, code="d", name="D", price=Decimal("1"), currency="TZS",
                      interval="day")
        self.assertEqual(rules.retry_after(plan, 3), timedelta(days=1))
        plan.every = 10
        self.assertEqual(rules.retry_after(plan, 3), timedelta(days=3))
        plan.interval, plan.every = "week", 1
        self.assertEqual(rules.retry_after(plan, 3), timedelta(days=3))


class Subscribing(Base):
    def test_subscribing_pays_by_mobile_money_and_each_period_is_charged_from_credit(self):
        plan = self.plan()
        out = self.subscribe(plan)
        self.assertEqual((out["checkout"]["amount"], self.till.charges[-1].description), ("10000.00", "Basic"))
        shown = self.mine("subscriptions.checkout.show", {"id": out["checkout"]["id"]})
        self.assertEqual(shown["status"], "done")
        sub = shown["subscription"]
        self.assertEqual((sub["status"], sub["grants_access"], sub["pays_by_phone"]), ("active", True, True))
        self.assertEqual(self.credit(), "0.00")
        with self.assertRaises(Conflict) as caught:
            self.subscribe(plan)
        self.assertEqual(caught.exception.code, "already_subscribed")

        self.mine("subscriptions.credit.add", {"place": self.org["id"], "amount": "10000", "phone": "0754000111"})
        self.assertEqual(self.credit(), "10000.00")
        self.assertEqual(self.due_now(sub["id"]), "succeeded")
        self.assertEqual(self.credit(), "0.00")
        self.assertEqual(self.due_now(sub["id"]), "failed")  # no credit: past due, and asked on the phone again
        after = self.mine("subscriptions.mine")["subscriptions"][0]
        self.assertEqual(after["status"], "active")  # the phone paid at once, so it was charged
        self.assertEqual(len(self.till.charges), 3)
        detail = self.manage("subscriptions.subscription.show", {"id": sub["id"]})
        self.assertEqual((detail["charges"], detail["paid"]), (3, "30000.00"))

    def test_a_charge_for_one_period_is_taken_once(self):
        plan = self.plan()
        sub = self.mine("subscriptions.checkout.show", {"id": self.subscribe(plan)["checkout"]["id"]})["subscription"]
        self.manage("subscriptions.credit.give", {"person": str(self.asha.id), "amount": "20000",
                                                  "reason": "Prepaid"})
        row = SubRow.objects.get(id=sub["id"])
        start = row.period_end
        self.assertEqual(self.due_now(sub["id"]), "succeeded")
        SubRow.objects.filter(id=sub["id"]).update(status="past_due", period_end=start)
        self.as_system(RENEW, {"id": sub["id"]}, container=self.org["id"])
        self.assertEqual(self.credit(), "10000.00")  # the same period again took nothing more

    def test_a_trial_is_had_once_and_its_end_is_the_first_charge(self):
        self.set("subscriptions.ask_to_pay", False)
        plan = self.plan(trial_days=14)
        out = self.subscribe(plan)
        self.assertEqual((out["status"], out["subscription"]["status"], self.till.charges), ("done", "trialing", []))
        sub = out["subscription"]
        self.assertEqual(self.due_now(sub["id"]), "failed")
        self.assertEqual(self.mine("subscriptions.mine")["subscriptions"][0]["status"], "past_due")
        self.mine("subscriptions.cancel", {"subscription": sub["id"], "at_period_end": False})
        again = self.subscribe(plan)
        self.assertEqual(again["checkout"]["amount"], "10000.00")  # no second trial: the price is asked
        self.assertEqual(self.mine("subscriptions.checkout.show", {"id": again["checkout"]["id"]})["status"], "done")

    def test_failed_charges_end_a_subscription_after_the_last_try(self):
        self.set("subscriptions.ask_to_pay", False)
        self.set("subscriptions.max_failures", 2)
        plan = self.plan()
        sub = self.mine("subscriptions.checkout.show", {"id": self.subscribe(plan)["checkout"]["id"]})["subscription"]
        self.assertEqual(self.due_now(sub["id"]), "failed")
        self.assertEqual(self.due_now(sub["id"]), "canceled")
        ended = self.mine("subscriptions.mine")["subscriptions"][0]
        self.assertEqual((ended["status"], ended["cancel_reason"], ended["grants_access"]),
                         ("canceled", "payment_failed", False))
        from siliconie.notifications.models import Notification

        self.assertEqual(sorted(Notification.objects.filter(recipient_id=self.asha.id).values_list("type", flat=True)),
                         ["subscriptions.canceled", "subscriptions.payment_failed", "subscriptions.started"])

    def test_paying_what_is_due_and_adding_credit_bring_a_past_due_subscription_back(self):
        self.set("subscriptions.ask_to_pay", False)
        plan = self.plan()
        sub = self.mine("subscriptions.checkout.show", {"id": self.subscribe(plan)["checkout"]["id"]})["subscription"]
        self.due_now(sub["id"])
        paid = self.mine("subscriptions.pay", {"subscription": sub["id"], "phone": "0754000111"})
        self.assertEqual(self.mine("subscriptions.checkout.show", {"id": paid["checkout"]["id"]})["subscription"]
                         ["status"], "active")
        with self.assertRaises(Conflict) as caught:
            self.mine("subscriptions.pay", {"subscription": sub["id"], "phone": "0754000111"})
        self.assertEqual(caught.exception.code, "nothing_due")
        self.due_now(sub["id"])
        self.mine("subscriptions.credit.add", {"place": self.org["id"], "amount": "15000", "phone": "0754000111"})
        self.assertEqual((self.mine("subscriptions.mine")["subscriptions"][0]["status"], self.credit()),
                         ("active", "5000.00"))

    def test_a_payment_that_fails_leaves_nothing_subscribed(self):
        self.till.answer = "failed"
        out = self.subscribe(self.plan())
        shown = self.mine("subscriptions.checkout.show", {"id": out["checkout"]["id"]})
        self.assertEqual((shown["status"], shown["subscription"]), ("failed", None))

    def test_ending_at_the_period_end_charges_nothing_more_and_can_be_taken_back(self):
        plan = self.plan(price="0")
        out = self.subscribe(plan)
        sub = out["subscription"]
        self.assertEqual((out["status"], sub["source"], self.till.charges), ("done", "free", []))
        self.mine("subscriptions.cancel", {"subscription": sub["id"]})
        self.mine("subscriptions.resume", {"subscription": sub["id"]})
        self.assertEqual(self.due_now(sub["id"]), "succeeded")
        self.mine("subscriptions.cancel", {"subscription": sub["id"]})
        self.assertEqual(self.due_now(sub["id"]), "canceled")
        self.assertEqual(self.mine("subscriptions.mine")["subscriptions"][0]["cancel_reason"], "period_end")


class Usage(Base):
    def test_hard_and_soft_limits_and_counters_that_start_again_each_period(self):
        from siliconie.subscriptions.interface import api

        plan = self.plan(price="0")
        self.manage("subscriptions.parameter.add", {"plan": plan["id"], "key": "api_calls", "name": "API calls",
                                                    "limit": 2, "reset": "period"})
        self.manage("subscriptions.parameter.add", {"plan": plan["id"], "key": "sms", "name": "SMS", "limit": 1,
                                                    "enforcement": "soft"})
        self.manage("subscriptions.parameter.add", {"plan": plan["id"], "key": "custom_domain",
                                                    "name": "Own domain", "value_type": "boolean", "limit": True})
        sub = self.subscribe(plan)["subscription"]
        ctx = self.ctx(self.asha, self.org["id"])
        self.assertTrue(api.has_access(ctx, self.asha.id, plan_code="basic"))
        self.assertTrue(api.entitlement(ctx, self.asha.id, "custom_domain")["value"])
        self.assertEqual(api.consume(ctx, self.asha.id, "api_calls", 2)["remaining"], 0)
        with self.assertRaises(Conflict) as caught:
            api.consume(ctx, self.asha.id, "api_calls")
        self.assertEqual(caught.exception.code, "limit_reached")
        self.assertFalse(api.check(ctx, self.asha.id, "api_calls")["allowed"])
        soft = api.consume(ctx, self.asha.id, "sms", 2)
        self.assertEqual((soft["allowed"], soft["exceeded"]), (True, True))
        self.due_now(sub["id"])
        self.assertTrue(api.check(ctx, self.asha.id, "api_calls")["allowed"])  # a new period
        used = {u["key"]: u["used"] for u in self.mine("subscriptions.usage.show", {"subscription": sub["id"]})
                ["usage"]}
        self.assertEqual(used, {"api_calls": 0, "custom_domain": None, "sms": 2})

        self.manage("subscriptions.parameter.update", {"plan": plan["id"], "key": "api_calls", "limit": 100})
        self.assertEqual(api.entitlement(ctx, self.asha.id, "api_calls")["limit"], 2)  # the copy stays


class Managing(Base):
    def test_managers_see_what_plans_bring_and_act_on_a_subscription(self):
        plan = self.plan()
        sub = self.mine("subscriptions.checkout.show", {"id": self.subscribe(plan)["checkout"]["id"]})["subscription"]
        over = self.manage("subscriptions.overview")
        row = over["plans"][0]
        self.assertEqual((row["counts"]["active"], row["monthly_recurring"], row["revenue_total"]),
                         (1, "10000.00", "10000.00"))
        self.assertEqual(over["totals"]["TZS"]["revenue_30d"], "10000.00")
        revenue = self.manage("subscriptions.revenue", {"days": 7})
        self.assertEqual((revenue["total"], revenue["daily"][0]["amount"]), ({"TZS": "10000.00"}, "10000.00"))
        listed = self.manage("subscriptions.subscriber.list", {"status": "active"})["items"]
        self.assertEqual(listed[0]["subscriber_name"], "Asha")

        end = SubRow.objects.get(id=sub["id"]).period_end
        self.manage("subscriptions.subscription.grant", {"id": sub["id"], "days": 10, "reason": "Outage"})
        self.assertEqual(SubRow.objects.get(id=sub["id"]).period_end, end + timedelta(days=10))
        self.manage("subscriptions.subscription.note", {"id": sub["id"], "note": "Called about the outage"})
        self.manage("subscriptions.subscription.cancel", {"id": sub["id"], "at_period_end": True})
        detail = self.manage("subscriptions.subscription.show", {"id": sub["id"]})
        self.assertEqual([a["action"] for a in detail["actions"]], ["cancel_at_period_end", "note", "grant_days"])
        self.assertTrue(detail["subscription"]["cancel_at_period_end"])
        self.manage("subscriptions.subscription.cancel", {"id": sub["id"]})
        with self.assertRaises(Conflict):
            self.manage("subscriptions.subscription.cancel", {"id": sub["id"]})
        _, other_token, other = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("subscriptions.subscription.show", {"id": sub["id"]}, token=other_token,
                      container=other["id"], audience="manage")

    def test_a_manager_retries_a_past_due_charge_after_giving_credit(self):
        self.set("subscriptions.ask_to_pay", False)
        plan = self.plan()
        sub = self.mine("subscriptions.checkout.show", {"id": self.subscribe(plan)["checkout"]["id"]})["subscription"]
        self.due_now(sub["id"])
        self.assertEqual(self.manage("subscriptions.subscription.retry", {"id": sub["id"]})["outcome"], "failed")
        given = self.manage("subscriptions.credit.give", {"person": str(self.asha.id), "amount": "10000",
                                                          "reason": "Goodwill"})
        self.assertEqual(given["balance"], "0.00")  # charged at once for what was past due
        self.assertEqual(self.mine("subscriptions.mine")["subscriptions"][0]["status"], "active")


class Codes(Base):
    def test_a_code_gives_a_plan_until_its_end_once_per_person(self):
        plan = self.plan()
        ends = (datetime.now(timezone.utc) + timedelta(days=30)).date().isoformat()
        self.manage("subscriptions.code.create", {"code": "TRAIN-2027", "plan": plan["id"], "ends_on": ends,
                                                  "max_uses": 1})
        seen = self.mine("subscriptions.code.preview", {"code": "train-2027"})
        self.assertEqual((seen["redeemable"], seen["plan"]["code"]), (True, "basic"))
        sub = self.mine("subscriptions.code.redeem", {"code": "TRAIN-2027"})
        self.assertEqual((sub["status"], sub["source"], sub["cancel_at_period_end"], sub["ends_on"]),
                         ("active", "code", True, ends))
        with self.assertRaises(Conflict) as caught:
            self.mine("subscriptions.code.redeem", {"code": "TRAIN-2027"})
        self.assertEqual(caught.exception.code, "code_already_used")
        _, juma = self.person("Juma")
        with self.assertRaises(Conflict) as caught:
            self.mine("subscriptions.code.redeem", {"code": "TRAIN-2027"}, token=juma)
        self.assertEqual(caught.exception.code, "code_used_up")
        self.assertEqual(self.due_now(sub["id"]), "canceled")  # it ends with the code, never charged
        self.assertEqual(self.till.charges, [])
        with self.assertRaises(Conflict) as caught:
            self.manage("subscriptions.code.create", {"code": "TRAIN-2027", "plan": plan["id"], "ends_on": ends})
        self.assertEqual(caught.exception.code, "code_taken")


    def test_a_plan_only_a_code_gives_cannot_be_taken_without_one(self):
        plan = self.plan("training", price="0", visibility="code")
        self.assertEqual(self.call("subscriptions.public.plans", {"place": self.org["id"]})["plans"], [])
        for token in (self.asha_token, self.boss_token):  # not even the place's own members
            self.assertEqual(self.mine("subscriptions.catalog.show", {"place": self.org["id"]}, token)["plans"], [])
            with self.assertRaises(NotFound):
                self.subscribe(plan, token)
        ends = (datetime.now(timezone.utc) + timedelta(days=3)).date().isoformat()
        self.manage("subscriptions.code.create", {"code": "CLASS-1", "plan": plan["id"], "ends_on": ends})
        sub = self.mine("subscriptions.code.redeem", {"code": "CLASS-1"})
        self.assertEqual((sub["status"], sub["ends_on"]), ("active", ends))
        self.assertEqual(self.due_now(sub["id"]), "canceled")


class PayForMe(Base):
    def test_others_pay_a_plan_for_you_and_you_are_subscribed(self):
        self.set("paylink.pfm_enabled", True)
        self.set("paylink.pfm_min_contribution", "1000")
        plan = self.plan(price="5000")
        req = self.mine("subscriptions.pfm.ask", {"plan": plan["id"], "message": "Help me join"})
        self.assertEqual((req["target"], req["state"]), ("5000.00", "open"))
        _, juma = self.person("Juma")
        self.call("paylink.pfm.contribute", {"slug": req["slug"], "phone": "0754000222", "amount": "5000"},
                  token=juma)
        subs = self.mine("subscriptions.mine")["subscriptions"]
        self.assertEqual((subs[0]["status"], subs[0]["source"], self.credit()), ("active", "pay_for_me", "0.00"))
        with self.assertRaises(Conflict) as caught:
            self.mine("subscriptions.pfm.ask", {"plan": plan["id"]})
        self.assertEqual(caught.exception.code, "already_subscribed")
