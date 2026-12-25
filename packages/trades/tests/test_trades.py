from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import TradesTestCase


class Layers(LayerTests):
    package = "siliconie.trades"


class Attacks(AttackTests):
    packages = ["trades"]


class Dealing(TradesTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.mine = self.owner("Mererani")
        self.buyer = self.person("Asha")
        self.lot = self.call("lots.lot.create", {"product": "Copper concentrate", "quantity": "30", "unit": "t"},
                             self.boss, self.mine)

    def seller(self, op, data):
        return self.call(f"trades.trade.{op}", data, self.boss, self.mine)

    def buyer_does(self, op, data):
        return self.call(f"trades.{op}", data, self.buyer, self.mine, audience="member")

    def pay(self, invoice, amount):
        self.call("billing.payment.record", {"invoice": invoice, "method": "cash", "amount": amount},
                  self.boss, self.mine)

    def agree(self, **more):
        return self.seller("create", {"person": str(self.buyer.id), "title": "Copper concentrate 25%",
                                      "quantity": "25", "unit_price": "4000", "lot": self.lot["id"],
                                      "deposit_percent": 20, "incoterm": "fob", "delivery_place": "Dar es Salaam",
                                      **more})

    def test_from_agreed_to_closed(self):
        t = self.agree()
        self.assertEqual((t["reference"][:2], t["total"], t["deposit"], t["unit"], t["incoterm"], t["stage"]),
                         ("T-", "100000.00", "20000.00", "t", "FOB", "agreed"))
        self.assertTrue(Notification.objects.filter(recipient_id=self.buyer.id, type="trades.trade.agreed").exists())
        with self.assertRaises(Conflict):  # nothing is billed before an order
            self.seller("confirm", {"id": t["id"]})
        self.buyer_does("order", {"id": t["id"], "po_number": "PO-7781"})
        t = self.seller("confirm", {"id": t["id"]})
        self.assertTrue(t["deposit_token"] and t["balance_token"])
        self.pay(t["deposit_invoice"], "20000")
        self.seller("inspect", {"id": t["id"], "found": {"net_weight": "24.9 t", "inspector": "SGS"}})
        t = self.seller("dispatch", {"id": t["id"], "shipment": {"truck": "T 123 ABC"}})
        self.assertEqual(t["stage"], "dispatched")
        lot = self.call("lots.lot.show", {"id": self.lot["id"]}, self.boss, self.mine)
        self.assertEqual((lot["quantity"], lot["history"][-1]["kind"], lot["history"][-1]["data"]["trade"]),
                         ("5.000", "sold", t["reference"]))
        t = self.buyer_does("receive", {"id": t["id"], "received": {"net_weight": "24.8 t"}})
        self.assertEqual(t["stage"], "delivered")  # not settled: the balance isn't paid
        self.pay(t["balance_invoice"], "80000")
        t = self.seller("show", {"id": t["id"]})
        self.assertEqual(t["stage"], "settled")
        self.buyer_does("dispute", {"id": t["id"], "note": "0.1 t short"})
        with self.assertRaises(Conflict):
            self.seller("close", {"id": t["id"]})
        self.seller("resolve", {"id": t["id"], "note": "Credit note for 0.1 t"})
        self.assertEqual(self.seller("close", {"id": t["id"]})["stage"], "closed")
        self.assertEqual([x["stage"] for x in t["timeline"]],
                         ["agreed", "ordered", "confirmed", "inspected", "dispatched", "delivered", "settled"])

    def test_cancelling(self):
        t = self.agree()
        self.buyer_does("order", {"id": t["id"]})
        t = self.seller("confirm", {"id": t["id"]})
        with self.assertRaises(Conflict):  # the buyer cancels only before confirmation
            self.buyer_does("cancel", {"id": t["id"], "reason": "Changed my mind"})
        self.pay(t["deposit_invoice"], "20000")
        off = self.seller("cancel", {"id": t["id"], "reason": "Mill broke down"})
        self.assertEqual(off["stage"], "cancelled")
        self.assertIn("Give back 20000.00 USD by hand", off["note"])
        self.assertEqual(self.call("lots.lot.show", {"id": self.lot["id"]}, self.boss, self.mine)["quantity"],
                         "30.000")
        early = self.agree()
        self.assertEqual(self.buyer_does("cancel", {"id": early["id"], "reason": "Found it nearer"})["stage"],
                         "cancelled")

    def test_checks(self):
        with self.assertRaises(Invalid):
            self.agree(quantity="31")
        with self.assertRaises(Invalid):
            self.agree(incoterm="XYZ")
        t = self.agree()
        stranger = self.person("Juma")
        with self.assertRaises(NotFound):
            self.call("trades.order", {"id": t["id"]}, stranger, self.mine, audience="member")
        boss, other = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("trades.trade.confirm", {"id": t["id"]}, boss, other)
        with self.assertRaises(Invalid):
            self.call("trades.trade.create", {"person": str(self.buyer.id), "title": "X", "quantity": "1",
                                              "unit_price": "1", "lot": self.lot["id"]}, boss, other)
