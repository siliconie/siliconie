from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import AssaysTestCase


class Layers(LayerTests):
    package = "siliconie.assays"


class Attacks(AttackTests):
    packages = ["assays"]


class Testing(AssaysTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.mine = self.owner("Geita Gold")
        self.assayer, self.checker = self.person("Juma"), self.person("Neema")
        for p, role in ((self.assayer, "assayer"), (self.checker, "assay_checker")):
            self.join(p, self.mine)
            self.grant(p, role, self.mine)
        self.lot = self.call("lots.lot.create", {"product": "Gold ore", "quantity": "25", "unit": "t",
                                                 "public": True}, self.boss, self.mine)

    def do(self, op, data, by):
        return self.call(f"assays.{op}", data, by, self.mine)

    def test_a_lab_result_on_a_lot_checked_by_someone_else(self):
        self.assertEqual([x["key"] for x in self.do("subjects", {}, self.assayer)["items"]], ["lots.lot"])
        with self.assertRaises(Invalid):  # a lab result needs its report
            self.do("assay.record", {"subject_type": "lots.lot", "subject": self.lot["id"], "source": "lab",
                                     "results": [{"name": "Au", "value": "12.4", "unit": "g/t"}]}, self.assayer)
        a = self.do("assay.record", {"subject_type": "lots.lot", "subject": self.lot["id"], "source": "lab",
                                     "lab_name": "SGS Mwanza", "report_file": "file-123", "sample_ref": "S-114",
                                     "sampled_on": "2026-12-01", "reported_on": "2026-12-08",
                                     "results": [{"name": "Au", "value": "12.40", "unit": "g/t"},
                                                 {"name": "Ag", "value": "3", "unit": "g/t"}]}, self.assayer)
        self.assertEqual((a["subject_label"], a["checked"], a["results"][0]["value"]),
                         (f"Gold ore ({self.lot['code']})", False, "12.4"))
        history = self.call("lots.lot.show", {"id": self.lot["id"]}, self.boss, self.mine)["history"]
        self.assertEqual((history[-1]["kind"], history[-1]["data"]["Au"], history[-1]["data"]["lab"]),
                         ("tested", "12.4 g/t", "SGS Mwanza"))
        with self.assertRaises(Forbidden):  # recorders don't check
            self.do("assay.check", {"id": a["id"]}, self.assayer)
        self.assertTrue(self.do("assay.check", {"id": a["id"], "note": "Matches the report"}, self.checker)["checked"])
        self.assertTrue(Notification.objects.filter(recipient_id=self.assayer.id, type="assays.checked").exists())
        with self.assertRaises(Forbidden):  # owners don't check their own either
            mine = self.do("assay.record", {"subject_type": "lots.lot", "subject": self.lot["id"],
                                            "results": [{"name": "Au", "value": "15", "unit": "g/t"}]}, self.boss)
            self.do("assay.check", {"id": mine["id"]}, self.boss)

    def test_latest_and_withdrawn(self):
        old = self.do("assay.record", {"subject_type": "lots.lot", "subject": self.lot["id"],
                                       "reported_on": "2026-11-01",
                                       "results": [{"name": "Au", "value": "10", "unit": "g/t"},
                                                   {"name": "Moisture", "value": "4", "unit": "%"}]}, self.assayer)
        new = self.do("assay.record", {"subject_type": "lots.lot", "subject": self.lot["id"],
                                       "reported_on": "2026-12-01",
                                       "results": [{"name": "Au", "value": "11", "unit": "g/t"}]}, self.assayer)
        got = {x["name"]: x["value"] for x in self.do("latest", {"subject_type": "lots.lot",
                                                                  "subject": self.lot["id"]}, self.boss)["items"]}
        self.assertEqual(got, {"Au": "11", "Moisture": "4"})
        self.do("assay.withdraw", {"id": new["id"], "reason": "Wrong sample"}, self.assayer)
        got = {x["name"]: x["value"] for x in self.do("latest", {"subject_type": "lots.lot",
                                                                  "subject": self.lot["id"]}, self.boss)["items"]}
        self.assertEqual(got["Au"], "10")
        with self.assertRaises(Conflict):
            self.do("assay.check", {"id": new["id"]}, self.checker)
        self.assertEqual(old["status"], "recorded")

    def test_checks(self):
        with self.assertRaises(Invalid):
            self.do("assay.record", {"subject_label": "Borehole 3", "results": [{"name": "pH", "value": "x"}]},
                    self.assayer)
        with self.assertRaises(Invalid):
            self.do("assay.record", {"subject_label": "Borehole 3", "results": [{"name": "pH", "value": "7"}],
                                     "sampled_on": "2026-12-08", "reported_on": "2026-12-01"}, self.assayer)
        free = self.do("assay.record", {"subject_label": "Borehole 3", "results": [{"name": "pH", "value": "7.2"}]},
                       self.assayer)
        self.assertEqual(free["subject_type"], "")
        boss, other = self.owner("Other")
        with self.assertRaises(Invalid):  # someone else's lot
            self.call("assays.assay.record", {"subject_type": "lots.lot", "subject": self.lot["id"],
                                              "results": [{"name": "Au", "value": "1"}]}, boss, other)
        with self.assertRaises(NotFound):
            self.call("assays.assay.show", {"id": free["id"]}, boss, other)
