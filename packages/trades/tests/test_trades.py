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


class FromAQuote(Dealing):
    def quote(self, lines):
        q = self.call("quotes.quote.set", {"person": str(self.buyer.id), "title": "Copper concentrate", "lines": lines,
                                           "deposit_percent": 20}, self.boss, self.mine)
        self.call("quotes.quote.send", {"id": q["id"]}, self.boss, self.mine)
        return q

    def test_an_accepted_quote_becomes_a_trade_billed_once(self):
        q = self.quote([{"description": "Copper concentrate 25%", "quantity": "10", "unit": "t", "unit_price": "4000"}])
        with self.assertRaises(Invalid):  # not accepted yet
            self.seller("from_quote", {"quote": q["id"], "lot": self.lot["id"]})
        got = self.call("quotes.accept", {"id": q["id"]}, self.buyer, self.mine, audience="member")
        t = self.seller("from_quote", {"quote": q["id"], "lot": self.lot["id"], "incoterm": "cif"})
        self.assertEqual((t["stage"], t["total"], t["quantity"], t["unit"], t["unit_price"], t["incoterm"]),
                         ("confirmed", "40000.00", "10.0000", "t", "4000.00", "CIF"))
        self.assertEqual((t["deposit_invoice"], t["balance_invoice"], t["quote"]),
                         (got["deposit_invoice"], got["balance_invoice"], q["id"]))
        with self.assertRaises(Conflict):  # one trade per quote
            self.seller("from_quote", {"quote": q["id"]})
        self.pay(t["deposit_invoice"], "8000")
        self.seller("dispatch", {"id": t["id"]})
        self.buyer_does("receive", {"id": t["id"], "received": {}})
        self.pay(t["balance_invoice"], "32000")  # the quote's invoice: the trade settles from it
        self.assertEqual(self.seller("show", {"id": t["id"]})["stage"], "settled")

    def test_quotes_with_several_lines_need_a_quantity(self):
        q = self.quote([{"description": "Copper", "quantity": "5", "unit": "t", "unit_price": "4000"},
                        {"description": "Trucking", "quantity": "1", "unit_price": "50000"}])
        self.call("quotes.accept", {"id": q["id"]}, self.buyer, self.mine, audience="member")
        with self.assertRaises(Invalid):
            self.seller("from_quote", {"quote": q["id"]})
        t = self.seller("from_quote", {"quote": q["id"], "quantity": "5", "unit": "t"})
        self.assertEqual((t["total"], t["unit_price"]), ("70000.00", "14000.00"))
        t = self.seller("cancel", {"id": t["id"], "reason": "Buyer changed plans"})
        self.assertEqual(t["stage"], "cancelled")
        self.assertIn("withdraw the quote", t["note"])


class Recalls(Dealing):
    def test_a_recalled_lot_is_noted_on_its_trades_and_their_buyers_told(self):
        t = self.agree(quantity="5")
        done = self.agree(quantity="5")
        self.seller("cancel", {"id": done["id"], "reason": "Wrong grade"})
        split = self.call("lots.lot.split", {"id": self.lot["id"], "parts": [{"quantity": "10"}]}, self.boss, self.mine)
        child = self.agree(quantity="5", lot=split["items"][0]["id"])
        self.call("lots.lot.recall", {"id": self.lot["id"], "reason": "Assay showed arsenic"}, self.boss, self.mine)
        for x in (t, child):
            got = self.seller("show", {"id": x["id"]})
            self.assertIn("Assay showed arsenic", got["timeline"][-1]["note"])
            self.assertEqual(got["stage"], "agreed")  # nothing else changes
        self.assertEqual(Notification.objects.filter(recipient_id=self.buyer.id, type="trades.trade.recalled").count(),
                         2)
        self.assertNotIn("Recalled", self.seller("show", {"id": done["id"]})["timeline"][-1]["note"])
