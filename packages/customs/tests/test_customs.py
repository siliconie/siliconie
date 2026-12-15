from decimal import Decimal

from siliconie.kernel import Conflict, Forbidden, Invalid, deliver
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.settlement.interface import api as settlement

LINES = [{"hs_code": "0901.11", "description": "Green coffee", "origin": "et", "quantity": "200", "value": "1000000"},
         {"hs_code": "8703.23", "description": "Used car", "origin": "JP", "value": "3000000"}]


class Layers(LayerTests):
    package = "siliconie.customs"


class Attacks(AttackTests):
    packages = ["customs"]


class Customs(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.agent, self.client = self.directory.add(), self.directory.add()
        self.agent_token, agent = self.auth.issue()
        self.client_token, client = self.auth.issue()
        for p in ("customs.clear", "customs.read"):
            self.grants.grant(agent, p, self.agent)
        self.grants.grant(client, "customs.read", self.client)
        for prefix, duty, excise in (("09", "25", "0"), ("0901", "35", "0"), ("8703", "25", "10")):
            self.as_agent("customs.tariff.set", {"hs_prefix": prefix, "duty": duty, "excise": excise, "vat": "18"})

    def as_agent(self, operation, data=None):
        with self.captureOnCommitCallbacks(execute=True):
            out = self.call(operation, data, token=self.agent_token, container=self.agent).data
        with self.captureOnCommitCallbacks(execute=True):
            deliver()
        return out

    def as_client(self, operation, data=None):
        return self.call(operation, data, token=self.client_token, container=self.client).data

    def draft(self, **extra):
        return self.as_agent("customs.declaration.create", {
            "direction": "import", "client": str(self.client.id), "lines": LINES, "freight": "300000",
            "insurance": "100000", "fee": "150000", "reference": "Coffee and car", **extra})

    def test_duties_follow_the_longest_rate_on_the_customs_value(self):
        d = self.draft()
        self.assertEqual(d["duties"], {"customs_value": "4400000.00", "duty": "1210000.00", "excise": "412500.00",
                                       "vat": "1084050.00", "total": "2706550.00"})
        self.assertEqual([x["hs_code"] for x in d["lines"]], ["090111", "870323"])
        self.assertEqual(d["lines"][0]["origin"], "ET")
        exported = self.draft(direction="export")
        self.assertEqual(exported["duties"]["total"], "0.00")

    def test_a_declaration_goes_from_draft_to_cleared_and_the_client_owes_duties_and_fee(self):
        d = self.draft()
        self.assertEqual(self.as_client("customs.declaration.mine")["items"], [])  # drafts are the agent's own
        self.as_agent("customs.declaration.submit", {"id": str(d["id"])})
        with self.assertRaises(Conflict):
            self.as_agent("customs.declaration.update", {"id": str(d["id"]), "fee": "1"})
        with self.assertRaises(Conflict):  # not before customs assessed it
            self.as_agent("customs.declaration.clear", {"id": str(d["id"])})
        self.as_agent("customs.declaration.hold", {"id": str(d["id"]), "reason": "Physical inspection"})
        assessed = self.as_agent("customs.declaration.assess", {"id": str(d["id"]), "entry_number": "TZDL-24-001",
                                                                "duties": "2700000"})
        self.assertEqual(assessed["duties"]["total"], "2700000.00")
        owed = settlement.balances(self.client.id)
        self.assertEqual([(str(x["place"]), x["owed"]) for x in owed], [(str(self.agent.id), Decimal("2850000.00"))])
        cleared = self.as_agent("customs.declaration.clear", {"id": str(d["id"]), "reason": "Released"})
        self.assertEqual([s["status"] for s in cleared["steps"]],
                         ["draft", "submitted", "held", "assessed", "cleared"])
        mine = self.as_client("customs.declaration.mine")["items"]
        self.assertEqual([(x["id"], x["entry_number"]) for x in mine], [(d["id"], "TZDL-24-001")])

    def test_a_code_without_a_rate_cannot_be_submitted(self):
        d = self.draft(lines=[{"hs_code": "6109", "description": "T-shirts", "origin": "CN", "value": "500"}])
        self.assertEqual(d["duties"], {})
        with self.assertRaises(Conflict) as caught:
            self.as_agent("customs.declaration.submit", {"id": str(d["id"])})
        self.assertEqual(caught.exception.code, "tariff_rate_missing")
        self.as_agent("customs.tariff.set", {"hs_prefix": "61", "duty": "25", "vat": "18"})
        self.assertEqual(self.as_agent("customs.declaration.submit", {"id": str(d["id"])})["status"], "submitted")

    def test_wrong_input_is_refused_and_others_cannot_reach_a_declaration(self):
        for wrong in ({"direction": "transit"}, {"lines": []},
                      {"lines": [{**LINES[0], "hs_code": "09"}]}, {"lines": [{**LINES[0], "origin": "Ethiopia"}]},
                      {"freight": "-1"}):
            with self.assertRaises(Invalid):
                self.draft(**wrong)
        with self.assertRaises(Invalid):
            self.as_agent("customs.tariff.set", {"hs_prefix": "09", "duty": "2000"})
        d = self.draft()
        with self.assertRaises(Forbidden):
            self.call("customs.declaration.show", {"id": str(d["id"])}, token=self.client_token,
                      container=self.agent)
        self.assertEqual([r["hs_prefix"] for r in self.as_agent("customs.tariff.list")], ["09", "0901", "8703"])
