import tempfile
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

from django.test import override_settings
from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, plugin, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.commerce.application import personal
from siliconie.commerce.application.ports import Shipping
from siliconie.commerce.domain import rules
from siliconie.commerce.interface import api as commerce
from siliconie.payments.interface.providers import Outcome, Provider, Started
from support import CommerceTestCase


class Layers(LayerTests):
    package = "siliconie.commerce"


class Rules(CommerceTestCase):
    def test_lines_and_orders_move_only_forward(self):
        self.assertEqual(rules.move_order("placed", "pay"), "paid")
        self.assertEqual(rules.move_line("ready", "complete"), "completed")
        self.assertEqual(rules.move_line("failed", "retry"), "pending")
        with self.assertRaises(Exception):
            rules.move_order("fulfilled", "cancel")
        with self.assertRaises(Exception):
            rules.move_line("completed", "fail")

    def test_an_address_needs_somewhere_to_go(self):
        from siliconie.geo.interface import api as geo  # commerce checks addresses with geo

        self.assertEqual(geo.address({"region": "Dar es Salaam", "lat": "-6.8", "lng": 39.2, "x": 1}),
                         {"region": "Dar es Salaam", "lat": -6.8, "lng": 39.2})
        with self.assertRaises(Exception):
            geo.address({"notes": "by the tree"})


class Courier(Shipping):
    """A stand-in carrier: delivers anywhere but Mars, for 3,000."""

    def __init__(self):
        self.sent, self.cancelled = [], []

    def quote(self, place, address, weight_grams, value, currency):
        if address.get("region") == "Mars":
            return None
        return {"fee": Decimal("3000"), "eta_days": 2, "weight": weight_grams}

    def ship(self, there, order):
        self.sent.append(order)
        return {"shipment": f"S{len(self.sent)}", "tracking_code": f"TRK{len(self.sent)}"}

    def cancel(self, there, shipment_id):
        self.cancelled.append(shipment_id)
        return True


class Base(CommerceTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(SILICONIE_LOCAL_DISK={"root": Path(folder.name)})
        settings.enable()
        self.addCleanup(settings.disable)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.asha, self.asha_token = self.person("Asha")

    def manage(self, operation, data=None, token=None, org=None):
        return self.call(operation, data, token=token or self.boss_token, container=(org or self.org)["id"],
                         audience="manage")

    def mine(self, operation, data=None, token=None):
        return self.call(operation, data, token=token or self.asha_token)

    def item(self, org=None, token=None, link="", **extra):
        data = {"title": "Soda 500ml", "base_price": "1000", "tracked": True, "opening": "10", **extra}
        made = self.manage("inventory.item.create", data, token=token, org=org)
        if link:
            self.manage("inventory.deliverable.create", {"item": made["id"], "kind": "link", "url": link,
                                                         "label": "Guide"})
        return self.manage("inventory.item.publish", {"id": made["id"]}, token=token, org=org)

    def variant(self, item):
        return item["variants"][0]["id"]

    def on_hand(self, item):
        shown = self.manage("inventory.item.show", {"id": item["id"]})["variants"][0]
        return shown["on_hand"], shown["reserved"]

    def buy(self, item, quantity="2", key="k1", **extra):
        self.mine("commerce.cart.add", {"variant": self.variant(item), "quantity": quantity})
        return self.mine("commerce.checkout", {"key": key, **extra})["orders"]

    def pay(self, order):
        return self.manage("billing.payment.record", {"invoice": order["invoice"], "method": "cash",
                                                      "amount": order["total"]})

    def order(self, order):
        return self.mine("commerce.order.show", {"id": order["id"]})

    def inbox(self, token):
        return [n["title"] for n in self.call("notifications.inbox.list", token=token)["items"]]


class Carts(Base):
    def test_the_cart_groups_by_place_at_today_s_prices(self):
        soda = self.item()
        other_boss, other_token, other = self.owner("Juma")
        bread = self.item(title="Bread", base_price="2500", tracked=False, org=other, token=other_token)
        self.mine("commerce.cart.add", {"variant": self.variant(soda), "quantity": "2"})
        cart = self.mine("commerce.cart.add", {"variant": self.variant(soda), "quantity": "1"})
        self.assertEqual(cart["places"][0]["lines"][0]["quantity"], "3")
        cart = self.mine("commerce.cart.add", {"variant": self.variant(bread)})
        self.assertEqual(sorted(p["subtotal"] for p in cart["places"]), ["2500.00", "3000.00"])
        self.manage("inventory.variant.update", {"id": self.variant(soda), "base_price": "1200"})
        cart = self.mine("commerce.cart.show")
        self.assertIn("3600.00", [p["subtotal"] for p in cart["places"]])
        line = [p for p in cart["places"] if p["subtotal"] == "3600.00"][0]["lines"][0]
        self.mine("commerce.cart.change", {"id": line["id"], "quantity": "1"})
        self.mine("commerce.cart.remove", {"id": line["id"]})
        self.assertEqual(len(self.mine("commerce.cart.show")["places"]), 1)
        with self.assertRaises(NotFound):
            self.call("commerce.cart.remove", {"id": line["id"]}, token=self.boss_token)

    def test_only_what_is_for_sale_goes_in(self):
        made = self.manage("inventory.item.create", {"title": "Draft", "base_price": "100"})
        with self.assertRaises(NotFound) as caught:
            self.mine("commerce.cart.add", {"variant": made["variants"][0]["id"]})
        self.assertEqual(caught.exception.code, "variant_not_for_sale")
        with self.assertRaises(Invalid):
            self.mine("commerce.cart.add", {"variant": self.variant(self.item()), "quantity": "0"})
        with self.assertRaises(Conflict) as caught:
            self.mine("commerce.checkout", {"key": "empty"})
        self.assertEqual(caught.exception.code, "cart_empty")


class Selling(Base):
    def test_a_checkout_makes_one_order_per_place_holding_stock_until_paid(self):
        soda = self.item()
        juma, juma_token, other = self.owner("Juma")
        bread = self.item(title="Bread", base_price="2500", org=other, token=juma_token)
        self.mine("commerce.cart.add", {"variant": self.variant(soda), "quantity": "2"})
        self.mine("commerce.cart.add", {"variant": self.variant(bread), "quantity": "1"})
        placed = self.mine("commerce.checkout", {"key": "k1"})["orders"]
        self.assertEqual(sorted(o["total"] for o in placed), ["2000.00", "2500.00"])
        self.assertEqual(self.mine("commerce.cart.show")["places"], [])
        again = self.mine("commerce.checkout", {"key": "k1"})["orders"]
        self.assertEqual({o["id"] for o in again}, {o["id"] for o in placed})
        self.assertEqual(self.on_hand(soda), ("10", "2"))
        mine = [o for o in placed if o["place"] == self.org["id"]][0]
        self.assertEqual((mine["status"], mine["method"]), ("placed", "pickup"))
        self.assertTrue(mine["invoice_token"] and mine["pickup_code"])
        theirs = self.manage("commerce.order.get", {"id": mine["id"]})
        self.assertNotIn("pickup_code", theirs)
        with self.assertRaises(NotFound):
            self.manage("commerce.order.get", {"id": mine["id"]}, token=juma_token, org=other)

        self.pay(mine)
        paid = self.order(mine)
        self.assertEqual((paid["status"], paid["lines"][0]["status"]), ("paid", "pending"))
        self.assertEqual(self.on_hand(soda), ("8", "0"))
        self.assertIn(f"Paid: order {mine['number']}", self.inbox(self.asha_token))
        self.assertIn(f"New order {mine['number']}", self.inbox(self.boss_token))

    def test_goods_are_made_ready_then_handed_over_with_the_buyer_s_code(self):
        order = self.buy(self.item())[0]
        self.pay(order)
        line = self.order(order)["lines"][0]["id"]
        self.manage("commerce.line.step", {"id": line, "action": "ready"})
        self.assertIn("Ready to collect: Soda 500ml", self.inbox(self.asha_token))
        with self.assertRaises(Conflict) as caught:
            self.manage("commerce.line.step", {"id": line, "action": "complete", "pickup_code": "000000x"})
        self.assertEqual(caught.exception.code, "wrong_pickup_code")
        self.manage("commerce.line.step", {"id": line, "action": "complete", "pickup_code": order["pickup_code"]})
        done = self.order(order)
        self.assertEqual((done["status"], done["lines"][0]["status"]), ("fulfilled", "completed"))
        self.assertIn(f"Order {order['number']} is complete", self.inbox(self.asha_token))

    def test_a_free_order_is_paid_at_once_and_digital_goods_are_handed_over(self):
        item = self.item(title="Free guide", kind="digital", base_price="0", tracked=False,
                         link="https://example.com/guide")
        order = self.buy(item, quantity="1")[0]
        self.assertEqual((order["status"], order["method"], order["invoice"]), ("fulfilled", "none", None))
        self.assertEqual(order["lines"][0]["status"], "completed")
        self.assertEqual(len(self.mine("inventory.grant.mine")["items"]), 1)

    def plan(self, **extra):
        data = {"code": "basic", "name": "Basic", "price": "5000", "currency": "TZS", "visibility": "public", **extra}
        return self.manage("subscriptions.plan.create", data)

    def test_a_plan_is_sold_like_anything_else_and_subscribes_the_buyer_once_paid(self):
        plan = self.plan()
        add = {"offer_type": "subscriptions.plan", "offer": plan["id"]}
        with self.assertRaises(Invalid):  # one of a plan at a time
            self.mine("commerce.cart.add", {**add, "quantity": "2"})
        cart = self.mine("commerce.cart.add", add)["places"][0]["lines"][0]
        self.assertEqual((cart["title"], cart["kind"], cart["unit_price"], cart["variant"]),
                         ("Basic", "subscription", "5000.00", None))
        order = self.mine("commerce.checkout", {"key": "plan"})["orders"][0]
        self.assertEqual((order["method"], order["total"], order["lines"][0]["fulfilment"]),
                         ("none", "5000.00", "subscription"))
        self.assertEqual(self.mine("subscriptions.mine")["subscriptions"], [])  # not before it is paid
        self.pay(order)
        shown = self.order(order)
        self.assertEqual((shown["status"], shown["lines"][0]["status"]), ("fulfilled", "completed"))
        live = self.mine("subscriptions.mine")["subscriptions"]
        self.assertEqual([(x["plan"]["name"], x["status"]) for x in live], [("Basic", "active")])
        with self.assertRaises(Conflict):  # they have it now
            self.mine("commerce.cart.add", add)
        with self.assertRaises(Conflict):  # and a plan is not sent back
            self.mine("commerce.return.ask", {"line": shown["lines"][0]["id"], "quantity": "1",
                                                  "reason": "Changed my mind"})

    def test_only_public_paid_active_plans_are_for_sale(self):
        for extra in ({"code": "inside", "visibility": "members"}, {"code": "free", "price": "0"}):
            with self.assertRaises(NotFound):
                self.mine("commerce.cart.add", {"offer_type": "subscriptions.plan", "offer": self.plan(**extra)["id"]})
        with self.assertRaises(NotFound):
            self.mine("commerce.cart.add", {"offer_type": "nothing.here", "offer": self.plan(code="x")["id"]})

    def test_a_service_is_booked_then_done(self):
        item = self.item(title="Haircut", kind="service", base_price="8000", tracked=False)
        order = self.buy(item, quantity="1")[0]
        self.assertEqual(order["method"], "none")
        self.pay(order)
        line = self.order(order)["lines"][0]["id"]
        with self.assertRaises(Conflict):
            self.manage("commerce.line.step", {"id": line, "action": "ready"})
        started = self.manage("commerce.line.step", {"id": line, "action": "start",
                                                     "scheduled_at": "2026-12-20T10:00:00+03:00"})
        self.assertEqual(started["detail"]["scheduled_at"], "2026-12-20T10:00:00+03:00")
        self.manage("commerce.line.step", {"id": line, "action": "complete"})
        self.assertEqual(self.order(order)["status"], "fulfilled")

    def test_a_service_s_slot_is_chosen_held_and_booked_once_paid(self):
        every_day = [{"days": [0, 1, 2, 3, 4, 5, 6], "from": "09:00", "to": "17:00"}]
        item = self.item(title="Massage", kind="service", base_price="20000", tracked=False,
                         details={"duration_minutes": 60, "capacity": 1, "hours": every_day})
        slot = self.call("inventory.public.slots", {"item": item["id"], "days": 2})["items"][-1]["starts_at"]
        with self.assertRaises(Invalid) as caught:
            self.mine("commerce.cart.add", {"variant": self.variant(item)})
        self.assertEqual(caught.exception.fields, {"slot": "required"})
        cart = self.mine("commerce.cart.add", {"variant": self.variant(item), "slot": slot})
        from datetime import datetime

        at = datetime.fromisoformat(slot)
        self.assertEqual(datetime.fromisoformat(cart["places"][0]["lines"][0]["slot"]), at)
        order = self.mine("commerce.checkout", {"key": "s1"})["orders"][0]
        line = self.order(order)["lines"][0]
        self.assertEqual(datetime.fromisoformat(line["detail"]["scheduled_at"]), at)
        left = {x["starts_at"]: x["left"] for x in self.call("inventory.public.slots", {"item": item["id"],
                                                                                        "days": 2})["items"]}
        self.assertEqual(left[slot], "0")  # held while it is paid for
        self.pay(order)
        booked = self.manage("inventory.booking.list", {"first": slot[:10]})["items"]
        self.assertEqual([(b["title"], b["status"]) for b in booked], [("Massage", "booked")])
        self.mine("commerce.cart.add", {"variant": self.variant(item), "slot": slot})
        with self.assertRaises(Conflict) as caught:
            self.mine("commerce.checkout", {"key": "s2"})
        self.assertEqual(caught.exception.code, "slot_full")
        soda = self.item()
        with self.assertRaises(Invalid):
            self.mine("commerce.cart.add", {"variant": self.variant(soda), "slot": slot})

    def test_an_unpaid_order_runs_out_and_lets_its_stock_go(self):
        soda = self.item()
        order = self.buy(soda)[0]
        later = timezone.now() + timedelta(minutes=31)
        from siliconie.kernel import jobs

        with mock.patch("django.utils.timezone.now", return_value=later), \
                mock.patch("siliconie.commerce.application.orders.now", return_value=later):
            with self.captureOnCommitCallbacks(execute=True):
                jobs.run_due(100)
        self.settle()
        gone = self.order(order)
        self.assertEqual((gone["status"], gone["cancel_reason"]), ("cancelled", "It was not paid in time."))
        self.assertEqual(self.on_hand(soda), ("10", "0"))
        invoice = self.manage("billing.invoice.show", {"id": order["invoice"]})
        self.assertEqual(invoice["status"], "void")

    def test_the_buyer_cancels_before_paying_and_the_place_after(self):
        soda = self.item()
        order = self.buy(soda)[0]
        self.mine("commerce.order.cancel", {"id": order["id"]})
        self.assertEqual(self.on_hand(soda), ("10", "0"))
        order = self.buy(soda, key="k2")[0]
        self.pay(order)
        with self.assertRaises(Forbidden) as caught:
            self.mine("commerce.order.cancel", {"id": order["id"]})
        self.assertEqual(caught.exception.code, "ask_the_place")
        with self.assertRaises(Invalid):
            self.manage("commerce.order.call_off", {"id": order["id"], "reason": ""})
        out = self.manage("commerce.order.call_off", {"id": order["id"], "reason": "Out of stock, sorry"})
        self.assertEqual((out["status"], out["refund_due"]), ("cancelled", "2000.00"))
        self.assertEqual(self.on_hand(soda), ("10", "0"))
        self.assertIn(f"Order {order['number']} was cancelled", self.inbox(self.asha_token))
        out = self.manage("commerce.refund.record", {"order": order["id"], "amount": "2000", "method": "cash"})
        self.assertEqual((out["refunded"], out["refund_due"]), ("2000.00", "0.00"))
        with self.assertRaises(Invalid):
            self.manage("commerce.refund.record", {"order": order["id"], "amount": "1"})
        self.assertIn(f"Refund on order {order['number']}", self.inbox(self.asha_token))

    def test_a_place_without_pickup_or_delivery_refuses_what_it_cannot_do(self):
        soda = self.item()
        self.mine("commerce.cart.add", {"variant": self.variant(soda)})
        with self.assertRaises(Conflict) as caught:
            self.mine("commerce.checkout", {"key": "d", "deliveries": {
                self.org["id"]: {"method": "delivery", "address": {"region": "Arusha"}, "phone": "0712"}}})
        self.assertEqual(caught.exception.code, "no_delivery_here")
        self.assertEqual(self.on_hand(soda), ("10", "0"))
        self.assertEqual(len(self.mine("commerce.cart.show")["places"]), 1)


class Delivering(Base):
    def setUp(self):
        super().setUp()
        self.courier = Courier()
        stack = registry.use("commerce.shipping", self.courier)
        stack.__enter__()
        self.addCleanup(stack.__exit__, None, None, None)

    def deliver_to(self, region="Arusha"):
        return {self.org["id"]: {"method": "delivery", "address": {"region": region, "street": "Moshi Rd"},
                                 "phone": "0712 000 000"}}

    def test_delivery_is_quoted_paid_for_and_followed_until_it_arrives(self):
        soda = self.item(details={"weight_grams": 500})
        self.mine("commerce.cart.add", {"variant": self.variant(soda), "quantity": "2"})
        quote = self.mine("commerce.delivery.quote", {"place": self.org["id"], "address": {"region": "Arusha"}})
        self.assertEqual((quote["fee"], quote["eta_days"]), ("3000.00", 2))
        with self.assertRaises(Conflict):
            self.mine("commerce.delivery.quote", {"place": self.org["id"], "address": {"region": "Mars"}})
        order = self.mine("commerce.checkout", {"key": "d", "deliveries": self.deliver_to()})["orders"][0]
        self.assertEqual((order["method"], order["shipping_fee"], order["total"]), ("delivery", "3000.00", "5000.00"))
        invoice = self.manage("billing.invoice.show", {"id": order["invoice"]})
        self.assertEqual([x["description"] for x in invoice["lines"]], ["Soda 500ml", "Delivery"])
        self.pay(order)
        self.assertEqual((self.courier.sent[0]["pickup_code"], self.courier.sent[0]["weight_grams"]),
                         (order["pickup_code"], 1000))
        shown = self.order(order)
        self.assertEqual((shown["tracking_code"], shown["lines"][0]["status"]), ("TRK1", "in_progress"))
        line = shown["lines"][0]["id"]
        with self.assertRaises(Conflict) as caught:
            self.manage("commerce.line.step", {"id": line, "action": "complete", "pickup_code": order["pickup_code"]})
        self.assertEqual(caught.exception.code, "delivered_by_carrier")
        self.assertFalse(commerce.shipment_moved(order["id"], "S9", "delivered"))
        with self.captureOnCommitCallbacks(execute=True):
            self.assertTrue(commerce.shipment_moved(order["id"], "S1", "delivered"))
        self.settle()
        self.assertEqual(self.order(order)["status"], "fulfilled")

    def test_a_failed_delivery_is_sent_again_and_a_paid_one_called_off_before_it_leaves(self):
        order = self.buy(self.item(), deliveries=self.deliver_to())[0]
        self.pay(order)
        with self.captureOnCommitCallbacks(execute=True):
            commerce.shipment_moved(order["id"], "S1", "failed", "Nobody home")
        self.settle()
        line = self.order(order)["lines"][0]
        self.assertEqual((line["status"], line["detail"]["reason"]), ("failed", "Nobody home"))
        self.assertIn("Needs attention: Soda 500ml", self.inbox(self.boss_token))
        self.manage("commerce.line.step", {"id": line["id"], "action": "retry"})
        self.assertEqual(self.order(order)["tracking_code"], "TRK2")
        self.manage("commerce.order.call_off", {"id": order["id"], "reason": "Road closed"})
        self.assertEqual(self.courier.cancelled, ["S2"])

    def test_no_delivery_where_the_carrier_does_not_go(self):
        self.mine("commerce.cart.add", {"variant": self.variant(self.item())})
        with self.assertRaises(Conflict) as caught:
            self.mine("commerce.checkout", {"key": "m", "deliveries": self.deliver_to("Mars")})
        self.assertEqual(caught.exception.code, "no_delivery_here")
        with self.assertRaises(Invalid):
            self.mine("commerce.checkout", {"key": "m", "deliveries": {
                self.org["id"]: {"method": "delivery", "address": {"region": "Arusha"}}}})


class After(Base):
    def received(self, quantity="2"):
        soda = self.item()
        order = self.buy(soda, quantity=quantity)[0]
        self.pay(order)
        line = self.order(order)["lines"][0]["id"]
        self.manage("commerce.line.step", {"id": line, "action": "complete", "pickup_code": order["pickup_code"]})
        return soda, order, line

    def test_a_return_is_asked_approved_received_back_on_the_shelf_and_refunded(self):
        soda, order, line = self.received()
        self.assertEqual(self.on_hand(soda), ("8", "0"))
        with self.assertRaises(Invalid):
            self.mine("commerce.return.ask", {"line": line, "quantity": "3", "reason": "Too many"})
        ret = self.mine("commerce.return.ask", {"line": line, "quantity": "1", "reason": "It was flat"})
        self.assertIn(f"Return asked on order {order['number']}", self.inbox(self.boss_token))
        with self.assertRaises(Invalid):
            self.mine("commerce.return.ask", {"line": line, "quantity": "2", "reason": "Both flat"})
        listed = self.manage("commerce.return.list", {"status": "requested"})["items"]
        self.assertEqual([r["id"] for r in listed], [ret["id"]])
        with self.assertRaises(Conflict):
            self.manage("commerce.return.receive", {"id": ret["id"]})
        approved = self.manage("commerce.return.decide", {"id": ret["id"], "approve": True})
        self.assertEqual(approved["amount"], "1000.00")
        self.assertIn(f"Your return on order {order['number']} was approved", self.inbox(self.asha_token))
        self.manage("commerce.return.receive", {"id": ret["id"]})
        self.assertEqual(self.on_hand(soda), ("9", "0"))
        done = self.manage("commerce.return.refund", {"id": ret["id"], "method": "mobile money"})
        self.assertEqual(done["status"], "refunded")
        shown = self.order(order)
        self.assertEqual((shown["refunded"], shown["lines"][0]["returned"]), ("1000.00", "1"))

    def test_a_refused_return_says_why_and_the_window_closes(self):
        soda, order, line = self.received()
        ret = self.mine("commerce.return.ask", {"line": line, "quantity": "1", "reason": "Changed my mind"})
        with self.assertRaises(Invalid):
            self.manage("commerce.return.decide", {"id": ret["id"], "approve": False})
        self.manage("commerce.return.decide", {"id": ret["id"], "approve": False, "note": "Opened bottles"})
        self.assertIn(f"Your return on order {order['number']} was refused", self.inbox(self.asha_token))
        later = timezone.now() + timedelta(days=8)
        with mock.patch("siliconie.commerce.application.after.now", return_value=later):
            with self.assertRaises(Conflict) as caught:
                self.mine("commerce.return.ask", {"line": line, "quantity": "1", "reason": "Flat"})
        self.assertEqual(caught.exception.code, "return_window_closed")

    def test_buyers_review_what_they_received_once_and_the_place_replies_once(self):
        soda, order, line = self.received()
        with self.assertRaises(NotFound):
            self.call("commerce.review.post", {"line": line, "rating": 5}, token=self.boss_token)
        with self.assertRaises(Invalid):
            self.mine("commerce.review.post", {"line": line, "rating": 6})
        review = self.mine("commerce.review.post", {"line": line, "rating": 4, "comment": "Cold and fresh"})
        with self.assertRaises(Conflict):
            self.mine("commerce.review.post", {"line": line, "rating": 5})
        self.manage("commerce.review.reply", {"id": review["id"], "text": "Thank you!"})
        with self.assertRaises(Conflict):
            self.manage("commerce.review.reply", {"id": review["id"], "text": "Again"})
        shown = self.call("commerce.reviews", {"item": soda["id"]})
        self.assertEqual((shown["count"], shown["average"]), (1, "4.00"))
        self.assertEqual((shown["items"][0]["by"], shown["items"][0]["reply"]), ("Asha", "Thank you!"))

    def test_a_person_s_orders_are_exported_and_forgotten(self):
        soda, order, line = self.received()
        self.mine("commerce.review.post", {"line": line, "rating": 5})
        with system_context(self.root.id) as ctx:
            data = personal.export(ctx, self.asha.id)
            self.assertEqual(data["orders"][0]["number"], order["number"])
            self.assertGreaterEqual(personal.erase(ctx, self.asha.id), 2)
        shown = self.manage("commerce.order.get", {"id": order["id"]})
        self.assertEqual((shown["buyer_name"], shown["total"]), ("", "2000.00"))
        self.assertEqual(self.call("commerce.reviews", {"item": soda["id"]})["count"], 0)



@plugin("drawer")
class Drawer(Provider):
    """A provider that takes charges at once, and answers refunds at once or later."""

    label = "Drawer"
    methods = ("mobile_money",)
    refunds = True

    def __init__(self):
        self.refund_answer, self.later, self.refunds_ = "succeeded", None, []

    def collect(self, ctx, charge):
        return Started(provider_ref=f"c-{charge.id[:8]}", status="succeeded")

    def refund(self, ctx, refund):
        self.refunds_.append(refund)
        return Started(provider_ref=f"r-{refund.id[:8]}", status=self.refund_answer)

    def check(self, ctx, payment):
        return None if self.later is None else Outcome(succeeded=self.later, id=payment.id, detail="Wallet closed")


class OnlineRefunds(Base):
    def setUp(self):
        super().setUp()
        self.drawer = Drawer()
        stack = registry.use("payments.provider", self.drawer)
        stack.__enter__()
        self.addCleanup(stack.__exit__, None, None, None)

    def run_at(self, when):
        from siliconie.kernel import jobs

        with mock.patch("django.utils.timezone.now", return_value=when), \
                mock.patch("siliconie.commerce.application.orders.now", return_value=when), \
                mock.patch("siliconie.inventory.application.stock.now", return_value=when):
            with self.captureOnCommitCallbacks(execute=True):
                jobs.run_due(100)
        self.settle()

    def ask_others(self, order):
        asked = self.mine("billing.public.ask", {"token": self.order(order)["invoice_token"]})
        self.settle()
        return asked["request"]["slug"]

    def test_an_order_others_pay_for_keeps_its_stock_while_they_do(self):
        self.as_system("kernel.settings.set", {"key": "paylink.pfm_enabled", "value": True}, container=self.org["id"])
        soda = self.item()
        order = self.buy(soda)[0]
        slug = self.ask_others(order)
        self.run_at(timezone.now() + timedelta(hours=2))  # well past the usual 30 minutes
        self.assertEqual((self.order(order)["status"], self.on_hand(soda)), ("placed", ("10", "2")))
        self.mine("paylink.pfm.cancel", {"slug": slug})  # nobody paid: the buyer may still pay another way
        self.settle()
        self.assertEqual(self.order(order)["status"], "placed")
        self.run_at(timezone.now() + timedelta(minutes=31))
        self.assertEqual((self.order(order)["status"], self.on_hand(soda)), ("cancelled", ("10", "0")))

        order = self.buy(soda, key="k2")[0]  # cancelling the order calls off its request, refunding everyone
        slug = self.ask_others(order)
        self.call("paylink.pfm.public.contribute", {"slug": slug, "phone": "0754000111", "amount": "1000"})
        self.mine("commerce.order.cancel", {"id": order["id"]})
        self.settle()
        self.assertEqual(self.call("paylink.pfm.public.show", {"slug": slug})["state"], "cancelled")
        waiting = self.manage("billing.invoice.show", {"id": order["invoice"]})["payments"][0]
        self.assertEqual((waiting["status"], waiting["failure"]), ("failed", "The invoice was called off."))
        self.assertEqual(self.on_hand(soda), ("10", "0"))

        order = self.buy(soda, key="k3")[0]  # paid in full by others: the order is paid like any other
        slug = self.ask_others(order)
        self.call("paylink.pfm.public.contribute", {"slug": slug, "phone": "0754000222", "amount": order["total"]})
        self.settle()
        self.assertEqual((self.order(order)["status"], self.on_hand(soda)), ("paid", ("8", "0")))

    def paid_online(self, quantity="2", key="k1"):
        order = self.buy(self.item(), quantity=quantity, key=key)[0]
        token = self.mine("commerce.order.show", {"id": order["id"]})["invoice_token"]
        self.call("billing.public.pay", {"token": token, "phone": "0754000123"})
        return self.manage("commerce.order.get", {"id": order["id"]})

    def test_a_cancelled_order_is_refunded_online_and_the_buyer_told(self):
        order = self.paid_online()
        self.assertEqual((order["status"], order["refundable_online"]), ("paid", "2000.00"))
        order = self.manage("commerce.order.call_off", {"id": order["id"], "reason": "Out of stock"})
        out = self.manage("commerce.refund.send", {"order": order["id"]})
        self.assertEqual((out["refunded"], out["refund_due"], out["refundable_online"]), ("2000.00", "0.00", "0.00"))
        self.assertEqual([(r["status"], r["online"], r["amount"]) for r in out["refunds"]], [("done", True, "2000.00")])
        self.assertEqual(self.drawer.refunds_[0].account, "0754000123")
        self.assertIn(f"Refund on order {order['number']}", self.inbox(self.asha_token))
        with self.assertRaises(Conflict) as caught:
            self.manage("commerce.refund.send", {"order": order["id"]})
        self.assertEqual(caught.exception.code, "nothing_to_refund_online")

    def test_a_refund_waits_for_the_provider_and_one_that_fails_can_be_sent_again(self):
        order = self.paid_online(quantity="3")
        self.drawer.refund_answer = "sent"
        with self.assertRaises(Invalid):
            self.manage("commerce.refund.send", {"order": order["id"], "amount": "3001"})
        out = self.manage("commerce.refund.send", {"order": order["id"], "amount": "1000"})
        self.assertEqual((out["refunded"], out["refundable_online"]), ("0.00", "2000.00"))
        sent = out["refunds"][0]
        self.assertEqual(sent["status"], "sent")
        with self.assertRaises(Invalid):  # what is on its way back cannot be recorded again
            self.manage("commerce.refund.record", {"order": order["id"], "amount": "2500", "method": "cash"})
        refund_payment = self._refund_payments()[0]
        self.drawer.later = False
        self.manage("payments.place.check", {"id": refund_payment})
        self.settle()
        out = self.manage("commerce.order.get", {"id": order["id"]})
        self.assertEqual([(r["status"], r["detail"]) for r in out["refunds"]], [("failed", "Wallet closed")])
        self.assertEqual((out["refunded"], out["refundable_online"]), ("0.00", "3000.00"))
        self.drawer.later = True
        self.manage("commerce.refund.send", {"order": order["id"], "amount": "1000"})
        self.manage("payments.place.check", {"id": self._refund_payments()[0]})
        self.settle()
        out = self.manage("commerce.order.get", {"id": order["id"]})
        self.assertEqual(sorted(r["status"] for r in out["refunds"]), ["done", "failed"])
        self.assertEqual((out["refunded"], out["refundable_online"]), ("1000.00", "2000.00"))

    def test_a_return_is_refunded_online_once_the_money_went_back(self):
        order = self.paid_online()
        mine = self.mine("commerce.order.show", {"id": order["id"]})
        self.manage("commerce.line.step", {"id": mine["lines"][0]["id"], "action": "complete",
                                           "pickup_code": mine["pickup_code"]})
        ret = self.mine("commerce.return.ask", {"line": mine["lines"][0]["id"], "quantity": "1", "reason": "Flat"})
        self.manage("commerce.return.decide", {"id": ret["id"], "approve": True})
        self.manage("commerce.return.receive", {"id": ret["id"]})
        self.drawer.refund_answer = "sent"
        listed = self.manage("commerce.return.list", {"status": "received"})["items"][0]
        self.assertEqual((listed["refund_online"], listed["refund_on_its_way"]), (True, False))
        sent = self.manage("commerce.return.refund", {"id": ret["id"], "online": True})
        self.assertEqual((sent["status"], sent["refund_on_its_way"]), ("received", True))  # until it went back
        with self.assertRaises(Conflict) as caught:
            self.manage("commerce.return.refund", {"id": ret["id"], "method": "cash"})
        self.assertEqual(caught.exception.code, "refund_on_its_way")
        self.drawer.later = False
        self.manage("payments.place.check", {"id": self._refund_payments()[0]})
        self.settle()
        listed = self.manage("commerce.return.list", {"status": "received"})["items"][0]
        self.assertEqual((listed["id"], listed["refund_failed"], listed["refund_online"]),
                         (ret["id"], "Wallet closed", True))
        self.drawer.later = True
        self.manage("commerce.return.refund", {"id": ret["id"], "online": True})
        self.manage("payments.place.check", {"id": self._refund_payments()[0]})
        self.settle()
        self.assertEqual(self.manage("commerce.return.list", {"status": "refunded"})["items"][0]["id"], ret["id"])
        shown = self.manage("commerce.order.get", {"id": order["id"]})
        self.assertEqual((shown["refunded"], shown["refundable_online"]), ("1000.00", "1000.00"))
        self.assertIn(f"Your return on order {order['number']} was refunded", self.inbox(self.asha_token))

    def test_an_order_paid_by_hand_cannot_be_refunded_online(self):
        order = self.buy(self.item())[0]
        self.pay(order)
        shown = self.manage("commerce.order.get", {"id": order["id"]})
        self.assertEqual(shown["refundable_online"], "0.00")
        with self.assertRaises(Conflict):
            self.manage("commerce.refund.send", {"order": order["id"]})

    def _refund_payments(self):
        from siliconie.payments.models import Payment

        return [str(p.id) for p in Payment.objects.filter(kind="refund", status="sent").order_by("-created_at")]


class Talking(Base):
    def open(self, order, token=None):
        return self.call("thread.subject.open", {"subject_type": "commerce.order", "subject_id": order["id"]},
                         token=token or self.asha_token)

    def said(self, thread, token=None):
        page = self.call("thread.messages", {"id": thread["id"], "limit": 100}, token=token or self.asha_token)
        return [m["data"]["code"] if m["kind"] == "system" else m["body"] for m in page["items"]]

    def test_the_buyer_and_staff_talk_about_an_order_and_its_steps_are_posted(self):
        soda = self.item()
        order = self.buy(soda)[0]
        t = self.open(order)
        self.assertEqual(t["title"], f"Order {order['number']}")
        stranger, stranger_token = self.person("Juma")
        with self.assertRaises(NotFound):
            self.open(order, stranger_token)
        self.call("thread.message.send", {"id": t["id"], "body": "Can I collect at five?"}, token=self.asha_token)
        self.assertEqual(self.open(order, self.boss_token)["id"], t["id"])
        self.call("thread.message.send", {"id": t["id"], "body": "Yes, any time"}, token=self.boss_token)
        self.pay(order)
        line = self.order(order)["lines"][0]["id"]
        self.manage("commerce.line.step", {"id": line, "action": "complete", "pickup_code": order["pickup_code"]})
        self.assertEqual(self.said(t), ["Can I collect at five?", "Yes, any time", "paid", "line_completed",
                                        "fulfilled"])

    def test_steps_wait_for_a_conversation_but_a_returns_answer_starts_one(self):
        from siliconie.thread.interface import api as threads

        soda = self.item()
        order = self.buy(soda)[0]
        self.pay(order)
        self.assertIsNone(threads.of_subject("commerce.order", order["id"]))
        line = self.order(order)["lines"][0]["id"]
        self.manage("commerce.line.step", {"id": line, "action": "complete", "pickup_code": order["pickup_code"]})
        ret = self.mine("commerce.return.ask", {"line": line, "quantity": "1", "reason": "Changed my mind"})
        self.assertIsNone(threads.of_subject("commerce.order", order["id"]))
        self.manage("commerce.return.decide", {"id": ret["id"], "approve": False, "note": "Opened bottles"})
        t = self.open(order)
        self.assertEqual(self.said(t), ["return_rejected"])
        page = self.call("thread.messages", {"id": t["id"]}, token=self.asha_token)["items"]
        self.assertIn("Opened bottles", page[0]["body"])
