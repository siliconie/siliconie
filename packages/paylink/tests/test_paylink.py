from contextlib import ExitStack
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound, plugin, registry
from siliconie.kernel.testing import LayerTests

from siliconie.paylink.domain import rules
from siliconie.paylink.domain.entities import Link
from siliconie.paylink.infrastructure.models import Link as LinkRow
from siliconie.payments.interface.providers import Provider, Started
from support import PaylinkTestCase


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


class Base(PaylinkTestCase):
    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")

    def manage(self, operation, data=None):
        return self.call(operation, data, token=self.boss_token, container=self.org["id"], audience="manage")

    def anyone(self, operation, data):
        return self.call(operation, data)  # not signed in, at the platform's root


class Links(Base):
    def test_a_fixed_link_is_paid_by_anyone_and_counts_what_it_took(self):
        link = self.manage("paylink.link.create", {"title": "  School  fee ", "amount": "15000",
                                                   "description": "Term 1"})
        self.assertEqual((link["title"], link["amount"], link["currency"], link["payable"]),
                         ("School fee", "15000.00", "TZS", True))
        self.assertEqual(len(link["slug"]), rules.SLUG_LENGTH)
        page = self.anyone("paylink.public.show", {"slug": link["slug"]})
        self.assertEqual((page["title"], page["amount"], page["payable"]), ("School fee", "15000.00", True))
        self.assertNotIn("collected", page)
        self.assertIn("mobile_money", page["methods"])  # how it can be paid now, from the providers

        paid = self.anyone("paylink.public.pay", {"slug": link["slug"], "phone": "0754000111", "name": "Asha"})
        self.assertEqual((paid["status"], paid["amount"]), ("succeeded", "15000.00"))
        self.assertEqual(self.till.charges[-1].description, "School fee")
        shown = self.manage("paylink.link.show", {"id": link["id"]})
        self.assertEqual((shown["use_count"], shown["collected"]), (1, "15000.00"))
        payments = self.manage("paylink.payment.list", {"link": link["id"]})["items"]
        self.assertEqual((payments[0]["payer_name"], payments[0]["status"]), ("Asha", "succeeded"))
        with self.assertRaises(Invalid):
            self.anyone("paylink.public.pay", {"slug": link["slug"], "phone": "0754000111", "amount": "100"})

    def test_a_link_another_system_made_is_kept_dated_as_there(self):
        from datetime import datetime, timezone as tz

        from siliconie.kernel.isolation import system_context
        from siliconie.paylink.interface import api

        then = datetime(2025, 3, 1, 9, 0, tzinfo=tz.utc)
        with system_context(self.org["id"]) as ctx:
            fixed = api.bring_in(ctx, "Ada", amount="2500.00", description="Old link", created_at=then)
            open_ = api.bring_in(ctx, "Tips", amount="0.00", active=False)
        page = self.anyone("paylink.public.show", {"slug": fixed})
        self.assertEqual((page["title"], page["amount"], page["payable"]), ("Ada", "2500.00", True))
        shut = self.anyone("paylink.public.show", {"slug": open_})
        self.assertEqual((shut["amount"], shut["payable"]), (None, False))

    def test_an_open_link_takes_what_the_payer_chooses_within_its_bounds(self):
        link = self.manage("paylink.link.create", {"title": "Donations", "amount_type": "open",
                                                   "min_amount": "1000", "max_amount": "50000"})
        for amount in (None, "500", "60000"):
            with self.assertRaises(Invalid):
                self.anyone("paylink.public.pay", {"slug": link["slug"], "phone": "0754000111", "amount": amount})
        self.till.answer = "sent"
        paid = self.anyone("paylink.public.pay", {"slug": link["slug"], "phone": "0754000111", "amount": "2500"})
        self.assertEqual(paid["status"], "sent")
        self.assertEqual(self.manage("paylink.link.show", {"id": link["id"]})["use_count"], 0)  # not yet paid
        with self.assertRaises(Invalid):
            self.manage("paylink.link.create", {"title": "Bad", "amount_type": "open", "amount": "100"})

    def test_a_payment_that_settles_later_counts_then_and_its_payer_can_follow_it(self):
        link = self.manage("paylink.link.create", {"title": "Bread", "amount": "2000"})
        self.till.answer = "sent"
        paid = self.anyone("paylink.public.pay", {"slug": link["slug"], "phone": "0754000111"})
        payment = self.manage("paylink.payment.list")["items"][0]["payment"]
        self._settle(payment)
        status = self.anyone("paylink.public.status", {"slug": link["slug"], "payment": paid["id"]})
        self.assertEqual(status["status"], "succeeded")
        self.assertEqual(self.manage("paylink.link.show", {"id": link["id"]})["collected"], "2000.00")
        other = self.manage("paylink.link.create", {"title": "Other", "amount": "1"})
        with self.assertRaises(NotFound):
            self.anyone("paylink.public.status", {"slug": other["slug"], "payment": paid["id"]})

    def _settle(self, payment_id):
        from uuid import UUID

        from siliconie.kernel.isolation import system_context
        from siliconie.payments.application import payments
        from siliconie.payments.interface.providers import Outcome

        with self.captureOnCommitCallbacks(execute=True):
            with system_context(self.org["id"]) as ctx:
                payments.settle(ctx, UUID(payment_id), Outcome(succeeded=True))
        self.settle()

    def test_a_paused_expired_or_used_up_link_cannot_be_paid(self):
        link = self.manage("paylink.link.create", {"title": "Invoice 42", "amount": "500", "max_uses": 1})
        self.anyone("paylink.public.pay", {"slug": link["slug"], "phone": "0754000111"})
        with self.assertRaises(Conflict) as used:
            self.anyone("paylink.public.pay", {"slug": link["slug"], "phone": "0754000111"})
        self.assertEqual(used.exception.code, "link_used_up")
        self.assertFalse(self.anyone("paylink.public.show", {"slug": link["slug"]})["payable"])

        open_one = self.manage("paylink.link.create", {"title": "Fees", "amount": "500"})
        self.manage("paylink.link.update", {"id": open_one["id"], "active": False})
        with self.assertRaises(Conflict):
            self.anyone("paylink.public.pay", {"slug": open_one["slug"], "phone": "0754000111"})
        changed = self.manage("paylink.link.update", {"id": open_one["id"], "active": True,
                                                      "expires_at": (timezone.now() - timedelta(days=1)).isoformat()})
        self.assertEqual(changed["not_payable_because"], "expired")
        changed = self.manage("paylink.link.update", {"id": open_one["id"], "clear": ["expires_at"],
                                                      "title": "Fees 2026"})
        self.assertEqual((changed["payable"], changed["title"], changed["slug"]),
                         (True, "Fees 2026", open_one["slug"]))

    def test_no_link_is_found_by_a_wrong_slug_or_from_another_place(self):
        with self.assertRaises(NotFound):
            self.anyone("paylink.public.show", {"slug": "nosuchlink"})
        link = self.manage("paylink.link.create", {"title": "Ours", "amount": "1"})
        _, other_token, other = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("paylink.link.show", {"id": link["id"]}, token=other_token, container=other["id"],
                      audience="manage")
        self.assertEqual(LinkRow.objects.count(), 1)


class Rules(PaylinkTestCase):
    def test_amounts_and_payability(self):
        link = Link(id=None, container_id=None, slug="x", title="t", currency="TZS", amount=Decimal("10"))
        now = timezone.now()
        self.assertEqual(rules.payable(link, now), "")
        link.expires_at = now
        self.assertEqual(rules.payable(link, now), "expired")
        self.assertEqual(rules.to_pay(link, None), Decimal("10"))
        with self.assertRaises(ValueError):
            rules.money("1.001", "amount")
        self.assertNotIn("0", rules.slug())


class Layers(LayerTests):
    package = "siliconie.paylink"
