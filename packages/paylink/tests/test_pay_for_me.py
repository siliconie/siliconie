from contextlib import ExitStack
from datetime import timedelta
from decimal import Decimal
from unittest import mock
from uuid import UUID

from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound, plugin, registry
from siliconie.kernel.isolation import system_context

from siliconie.paylink.application import pfm as app
from siliconie.paylink.domain import pfm
from siliconie.paylink.domain.errors import Rejected
from siliconie.paylink.models import Contribution, Request
from siliconie.payments.application import ledger, payments
from siliconie.payments.interface.providers import Outcome, Provider, Started
from siliconie.payments.models import Account, Payment
from support import PaylinkTestCase


@plugin("till")
class Till(Provider):
    """Takes and sends mobile money; its payer confirms at once, or later."""

    label = "Till"
    methods = ("mobile_money", "card")
    payouts = True
    payout_methods = ("mobile_money",)

    def __init__(self):
        self.answer, self.charges, self.payouts_sent = "succeeded", [], []

    def collect(self, ctx, charge):
        self.charges.append(charge)
        if charge.method == "card":
            return Started(provider_ref=f"t-{charge.id[:8]}", next_url=f"https://cards.example/{charge.id}")
        return Started(provider_ref=f"t-{charge.id[:8]}", status=self.answer)

    def pay_out(self, ctx, payout):
        self.payouts_sent.append(payout)
        return Started(provider_ref=f"p-{payout.id[:8]}", status="succeeded")


class Base(PaylinkTestCase):
    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.asha, self.asha_token = self.person("Asha")
        self.juma, self.juma_token = self.person("Juma")
        self.set("paylink.pfm_enabled", True)
        self.link = self.manage("paylink.link.create", {"title": "Laptop", "amount": "15000"})

    def set(self, key, value):
        self.as_system("kernel.settings.set", {"key": key, "value": value}, container=self.org["id"])

    def manage(self, operation, data=None):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def member(self, operation, data, token=None):
        return self.call(operation, data, token=token or self.asha_token)

    def anyone(self, operation, data):
        return self.call(operation, data)

    def start(self, **more):
        return self.member("paylink.pfm.start", {"link": self.link["slug"], **more})

    def give(self, slug, amount, name="", **more):
        return self.anyone("paylink.pfm.public.contribute", {"slug": slug, "phone": "0754000111",
                                                             "amount": amount, "name": name, **more})

    def page(self, slug):
        return self.anyone("paylink.pfm.public.show", {"slug": slug})

    def mine(self, slug, token=None):
        return self.member("paylink.pfm.show", {"slug": slug}, token=token)

    def statuses(self, slug, token=None):
        return [c["status"] for c in self.mine(slug, token)["contributions"]]

    def run_out(self, slug):
        """The request's time is up: its expiry job runs."""
        Request.objects.filter(slug=slug).update(expires_at=timezone.now() - timedelta(seconds=1))
        row = Request.objects.get(slug=slug)
        self.as_system(app.EXPIRE, {"id": str(row.id)}, container=row.container_id)

    def hold_money(self):
        with system_context(self.root.id) as ctx:
            ledger.set_custody(ctx, UUID(self.org["id"]), True)

    def balance(self):
        found = Account.objects.filter(kind="held", container_id=self.org["id"]).first()
        return found.balance if found else None

    def escrowed(self):
        return sum((a.balance for a in Account.objects.filter(kind="escrow")), Decimal("0"))


class Requests(Base):
    def test_friends_pay_a_link_together_and_the_place_gets_it_once_the_goal_is_met(self):
        req = self.start(message="Help me get my laptop for school")
        self.assertEqual((req["target"], req["state"], req["remaining"], req["requester"]),
                         ("15000.00", "open", "15000.00", str(self.asha.id)))
        with self.assertRaises(Invalid):
            self.give(req["slug"], "15000.01")
        first = self.give(req["slug"], "10000", name="Juma", message="Good luck")
        self.assertEqual(first["status"], "pending")  # until payments' event comes
        self.assertEqual(self.statuses(req["slug"]), ["held"])
        self.give(req["slug"], "5000", name="Neema", anonymous=True)
        shown = self.page(req["slug"])
        self.assertEqual((shown["state"], shown["collected"], shown["remaining"], shown["open"]),
                         ("funded", "15000.00", "0.00", False))
        self.assertEqual([(c["name"], c["message"]) for c in shown["contributions"]],
                         [("Juma", "Good luck"), (None, "")])
        self.assertNotIn("phone", str(shown))
        link = self.manage("paylink.link.show", {"id": self.link["id"]})
        self.assertEqual((link["use_count"], link["collected"]), (1, "15000.00"))
        self.assertEqual(self.statuses(req["slug"]), ["released", "released"])
        with self.assertRaises(Conflict) as closed:
            self.give(req["slug"], "1000")
        self.assertEqual(closed.exception.code, "request_funded")
        paid_by = Contribution.objects.get(id=first["id"]).payment_id
        self.assertEqual(Payment.objects.get(id=paid_by).purpose, "paylink.pfm")

    def test_the_funded_event_tells_other_packages(self):
        with mock.patch("siliconie.paylink.application.pfm.RequestFunded", wraps=app.RequestFunded) as funded:
            req = self.start()
            self.give(req["slug"], "15000")
        self.assertEqual(funded.call_count, 1)
        self.assertEqual((funded.call_args.kwargs["amount"], str(funded.call_args.kwargs["requester"])),
                         ("15000.00", str(self.asha.id)))

    def test_an_open_link_lets_the_requester_choose_the_goal_within_its_bounds(self):
        self.link = self.manage("paylink.link.create", {"title": "Fees", "amount_type": "open",
                                                        "min_amount": "5000", "max_amount": "50000"})
        with self.assertRaises(Invalid):
            self.start(amount="60000")
        self.assertEqual(self.start(amount="20000")["target"], "20000.00")

    def test_an_expired_or_cancelled_request_refunds_everyone(self):
        req = self.start()
        self.give(req["slug"], "4000")
        self.give(req["slug"], "3000")
        self.run_out(req["slug"])
        self.assertEqual(self.page(req["slug"])["state"], "expired")
        self.assertEqual(self.statuses(req["slug"]), ["refunded", "refunded"])
        self.assertEqual([p.amount for p in self.till.payouts_sent], [Decimal("4000.00"), Decimal("3000.00")])

        other = self.start()
        self.give(other["slug"], "2000")
        with self.assertRaises(NotFound):
            self.member("paylink.pfm.cancel", {"slug": other["slug"]}, token=self.juma_token)
        cancelled = self.member("paylink.pfm.cancel", {"slug": other["slug"]})
        self.assertEqual((cancelled["state"], cancelled["reason"]), ("cancelled", "requester"))
        self.assertEqual(self.statuses(other["slug"]), ["refunded"])
        with self.assertRaises(Conflict):
            self.member("paylink.pfm.cancel", {"slug": other["slug"]})

    def test_a_started_payment_reserves_its_part_for_a_while(self):
        self.till.answer = "sent"
        req = self.start()
        self.give(req["slug"], "10000")
        self.assertEqual(self.page(req["slug"])["remaining"], "5000.00")
        with self.assertRaises(Invalid):
            self.give(req["slug"], "6000")
        Contribution.objects.update(reserved_until=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.page(req["slug"])["remaining"], "15000.00")
        self.give(req["slug"], "6000")

    def test_money_that_comes_after_the_goal_stays_with_the_place_and_after_expiry_goes_back(self):
        self.till.answer = "sent"
        req = self.start()
        slow = self.give(req["slug"], "5000")
        Contribution.objects.update(reserved_until=timezone.now() - timedelta(seconds=1))
        self.till.answer = "succeeded"
        self.give(req["slug"], "15000")
        self.settle_charge(slow["id"])
        late = self.mine(req["slug"])["contributions"][0]
        self.assertEqual((late["status"], late["late"]), ("released", True))
        self.assertEqual(self.page(req["slug"])["collected"], "15000.00")

        self.till.answer = "sent"
        other = self.start()
        slow = self.give(other["slug"], "5000")
        self.run_out(other["slug"])
        self.settle_charge(slow["id"])
        late = self.mine(other["slug"])["contributions"][0]
        self.assertEqual((late["status"], late["late"]), ("refunded", True))

    def settle_charge(self, contribution_id):
        payment_id = Contribution.objects.get(id=contribution_id).payment_id
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(UUID(self.org["id"])) as ctx:
                payments.settle(ctx, payment_id, Outcome(succeeded=True))
        self.settle()

    def test_a_contribution_and_a_link_payment_may_be_made_by_card_on_the_providers_page(self):
        req = self.start()
        card = {"method": "card", "phone": "asha@example.com", "payer": {"name": "Asha", "city": "Arusha"},
                "return_url": "https://pay.example/back"}
        given = self.anyone("paylink.pfm.public.contribute", {"slug": req["slug"], "amount": "5000", **card})
        self.assertEqual((given["status"], given["next_url"]),
                         ("pending", f"https://cards.example/{self.till.charges[-1].id}"))
        self.assertEqual((self.till.charges[-1].payer["city"], self.till.charges[-1].return_url),
                         ("Arusha", "https://pay.example/back"))
        paid = self.anyone("paylink.public.pay", {"slug": self.link["slug"], **card})
        self.assertTrue(paid["next_url"].startswith("https://cards.example/"))
        self.assertEqual(self.till.charges[-1].method, "card")

    def test_people_see_their_requests_and_the_place_sees_all(self):
        req = self.start()
        self.give(req["slug"], "1000")
        self.assertEqual([r["slug"] for r in self.member("paylink.pfm.mine", {})["items"]], [req["slug"]])
        self.assertEqual(self.member("paylink.pfm.mine", {}, token=self.juma_token)["items"], [])
        with self.assertRaises(NotFound):
            self.mine(req["slug"], token=self.juma_token)
        listed = self.manage("paylink.pfm.list", {})["items"]
        self.assertEqual([r["slug"] for r in listed], [req["slug"]])
        shown = self.manage("paylink.pfm.place.show", {"id": listed[0]["id"]})
        self.assertEqual(shown["contributions"][0]["amount"], "1000.00")
        with self.assertRaises(NotFound):
            self.anyone("paylink.pfm.public.show", {"slug": "nothing123"})


class Escrow(Base):
    def test_while_the_platform_holds_the_money_contributions_wait_in_escrow(self):
        self.hold_money()
        req = self.start()
        self.give(req["slug"], "10000")
        self.assertEqual((self.balance(), self.escrowed()), (Decimal("0.00"), Decimal("10000.00")))
        with self.assertRaises(Invalid):  # the place cannot pay out what is set aside
            self.manage("payments.place.pay_out", {"amount": "100", "account": "0754000111"})
        self.give(req["slug"], "5000")
        self.assertEqual((self.balance(), self.escrowed()), (Decimal("15000.00"), Decimal("0.00")))

    def test_a_refund_gives_back_what_was_set_aside_less_the_platforms_fee(self):
        self.hold_money()
        with system_context(self.root.id) as ctx:
            from siliconie.payments.application import fees

            fees.put(ctx, "collect", percent="2")
        req = self.start()
        self.give(req["slug"], "10000")
        self.assertEqual(self.escrowed(), Decimal("9800.00"))
        self.run_out(req["slug"])
        self.assertEqual(self.till.payouts_sent[-1].amount, Decimal("9800.00"))
        self.assertEqual((self.balance(), self.escrowed()), (Decimal("0.00"), Decimal("0.00")))
        self.assertEqual(self.statuses(req["slug"]), ["refunded"])
        with system_context(self.root.id) as ctx:
            self.assertTrue(ledger.check()["balanced"])

    def test_a_refund_that_fails_can_be_tried_again(self):
        req = self.start()
        self.give(req["slug"], "3000")
        with mock.patch.object(Till, "payouts", False):
            self.run_out(req["slug"])
        contribution = self.mine(req["slug"])["contributions"][0]
        self.assertEqual((contribution["status"], contribution["detail"]), ("refund_failed", "payments_not_set_up"))
        retried = self.manage("paylink.pfm.refund.retry", {"id": contribution["id"]})
        self.assertEqual(retried["status"], "refunding")
        self.settle()
        self.assertEqual(self.statuses(req["slug"]), ["refunded"])
        with self.assertRaises(Conflict):
            self.manage("paylink.pfm.refund.retry", {"id": contribution["id"]})


class Shares(Base):
    def share(self, slug, amount, token=None):
        return self.member("paylink.pfm.share", {"slug": slug, "amount": amount}, token=token or self.juma_token)

    def test_shares_fill_part_of_a_request(self):
        self.hold_money()
        req = self.start()
        share = self.share(req["slug"], "6000")
        self.assertEqual((share["share"], share["parent"], share["depth"], share["target"]),
                         (True, req["slug"], 1, "6000.00"))
        parent_ends = Request.objects.get(slug=req["slug"]).expires_at
        self.assertLessEqual(Request.objects.get(slug=share["slug"]).expires_at,
                             parent_ends - timedelta(minutes=60))
        for token, slug, code in ((self.asha_token, req["slug"], "share_own_request"),
                                  (self.juma_token, req["slug"], "already_sharing"),
                                  (self.asha_token, share["slug"], "share_too_deep")):
            with self.assertRaises(Conflict) as refused:
                self.share(slug, "1000", token=token)
            self.assertEqual(refused.exception.code, code)
        with self.assertRaises(Invalid):  # 15000 less Juma's pledge leaves 9000
            self.share(req["slug"], "9000.01", token=self.boss_token)

        self.give(share["slug"], "4000")
        shown = self.page(req["slug"])
        self.assertEqual([(x["slug"], x["collected"]) for x in shown["collecting"]], [(share["slug"], "4000.00")])
        self.assertFalse(shown["yours"])
        self.assertTrue(self.call("paylink.pfm.public.show", {"slug": req["slug"]}, token=self.asha_token)["yours"])
        self.give(share["slug"], "2000")
        self.assertEqual(self.page(share["slug"])["state"], "funded")
        self.assertEqual(self.page(req["slug"])["collecting"], [])  # it counts now
        parent = self.page(req["slug"])
        self.assertEqual((parent["collected"], parent["contributors"], parent["contributions"][0]["share"]),
                         ("6000.00", 1, True))
        self.assertEqual(self.escrowed(), Decimal("6000.00"))  # moved to the request's own escrow
        self.give(req["slug"], "9000")
        self.assertEqual(self.page(req["slug"])["state"], "funded")
        self.assertEqual((self.balance(), self.escrowed()), (Decimal("15000.00"), Decimal("0.00")))
        self.assertEqual(self.statuses(share["slug"], self.juma_token), ["released", "released"])

    def test_when_the_request_closes_a_funded_share_is_refunded_through_it(self):
        req = self.start()
        share = self.share(req["slug"], "5000")
        self.give(share["slug"], "5000")
        self.give(req["slug"], "1000")
        self.run_out(req["slug"])
        self.assertEqual(self.statuses(req["slug"]), ["refunded", "refunded"])
        closed = self.mine(share["slug"], self.juma_token)
        self.assertEqual((closed["state"], closed["reason"], [c["status"] for c in closed["contributions"]]),
                         ("cancelled", "request_closed", ["refunded"]))
        self.assertEqual(sorted(p.amount for p in self.till.payouts_sent), [Decimal("1000.00"), Decimal("5000.00")])

    def test_an_open_share_closes_with_its_request_and_its_money_goes_back(self):
        req = self.start()
        share = self.share(req["slug"], "5000")
        self.give(share["slug"], "2000")
        self.give(req["slug"], "15000")  # met without the share
        closed = self.mine(share["slug"], self.juma_token)
        self.assertEqual((closed["state"], closed["reason"], [c["status"] for c in closed["contributions"]]),
                         ("cancelled", "request_closed", ["refunded"]))

    def test_shares_follow_the_places_policy(self):
        req = self.start()
        self.set("paylink.pfm_share_depth", 0)
        with self.assertRaises(Conflict) as off:
            self.share(req["slug"], "1000")
        self.assertEqual(off.exception.code, "shares_off")


class Policy(Base):
    def test_a_place_turns_pay_for_me_on_and_sets_its_rules(self):
        self.set("paylink.pfm_enabled", False)
        with self.assertRaises(Conflict) as off:
            self.start()
        self.assertEqual(off.exception.code, "pay_for_me_off")
        self.set("paylink.pfm_enabled", True)
        self.set("paylink.pfm_open_per_person", 1)
        req = self.start()
        with self.assertRaises(Conflict):
            self.start()
        self.set("paylink.pfm_guests", False)
        with self.assertRaises(Conflict) as guests:
            self.give(req["slug"], "1000")
        self.assertEqual(guests.exception.code, "sign_in_to_contribute")
        given = self.member("paylink.pfm.contribute", {"slug": req["slug"], "phone": "0754000111",
                                                       "amount": "1000"}, token=self.juma_token)
        self.assertEqual(self.mine(req["slug"])["contributions"][0]["person"], str(self.juma.id))
        self.assertEqual(given["status"], "pending")
        with self.assertRaises(Invalid):
            self.member("paylink.pfm.contribute", {"slug": req["slug"], "phone": "0754000111",
                                                   "amount": "999"}, token=self.juma_token)

    def test_requesters_may_only_make_the_rules_stricter_where_the_place_allows(self):
        with self.assertRaises(Invalid) as refused:
            self.start(limits={"guests": False})
        self.assertEqual(refused.exception.fields, {"limits": "limits_not_allowed"})
        self.set("paylink.pfm_requester_limits", True)
        with self.assertRaises(Invalid):
            self.start(limits={"min_contribution": "500"})
        req = self.start(limits={"min_contribution": "3000", "guests": False})
        self.assertEqual(req["limits"], {"min_contribution": "3000.00", "guests": False})
        with self.assertRaises(Conflict):
            self.give(req["slug"], "3000")

    def test_rules(self):
        policy = pfm.Policy(min_contribution=Decimal("1000"), share_depth=2)
        self.assertEqual(pfm.stricter(policy, {"min_contribution": "500", "share_depth": 5, "guests": True}),
                         policy)  # nothing looser sticks
        self.assertEqual(pfm.stricter(policy, {"share_depth": 0}).share_depth, 0)
        req = pfm.Request(id=UUID(int=1), container_id=UUID(int=2), link_id=UUID(int=3), slug="s", title="t",
                          currency="TZS", target=Decimal("5000"), requester=UUID(int=4),
                          collected=Decimal("4500"))
        at = timezone.now()
        self.assertEqual(pfm.contribution(req, policy, Decimal("0"), at, "500", signed_in=False), Decimal("500"))
        with self.assertRaises(Rejected):
            pfm.contribution(req, policy, Decimal("0"), at, "499", signed_in=False)
        with self.assertRaises(Rejected):
            pfm.contribution(req, policy, Decimal("0"), at, "10.001", signed_in=False)
        self.assertEqual(pfm.public_name(pfm.Contribution(id=UUID(int=5), request_id=req.id,
                                                          container_id=req.container_id, amount=Decimal("1"),
                                                          currency="TZS", name="Asha"), False), None)
