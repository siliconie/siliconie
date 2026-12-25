from datetime import date, timedelta

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests

from support import InsuranceTestCase


class Layers(LayerTests):
    package = "siliconie.insurance"


class Attacks(AttackTests):
    packages = ["insurance"]


class Claiming(InsuranceTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.clinic = self.owner("Daktari")
        self.staff = {}
        for name, role in (("Rehema", "receptionist"), ("Kassim", "claims_clerk")):
            p = self.person(name)
            self.join(p, self.clinic)
            self.grant(p, role, self.clinic)
            self.staff[name] = p
        self.nhif = self.call("insurance.scheme.set", {"name": "NHIF", "kind": "public"}, self.boss, self.clinic)
        self.amina = self.call("patients.patient.register", {"name": "Amina Juma"}, self.staff["Rehema"],
                               self.clinic)
        today = date.today()
        self.cover = self.do("cover.add", {"patient": self.amina["id"], "scheme": self.nhif["id"],
                                           "member_number": "NH-001", "valid_from": (today - timedelta(days=30)).isoformat(),
                                           "valid_to": (today + timedelta(days=300)).isoformat()}, "Rehema")
        self.visit = self.call("visits.visit.start", {"patient": self.amina["id"]}, self.staff["Rehema"],
                               self.clinic)

    def do(self, op, data, who="Kassim"):
        return self.call(f"insurance.{op}", data, self.staff[who], self.clinic)

    def draft(self):
        return self.do("claim.draft", {"visit": self.visit["id"], "cover": self.cover["id"], "items": [
            {"description": "Consultation", "amount": "20000"},
            {"description": "Malaria test", "code": "MRDT", "amount": "5000"},
            {"description": "Artemether-lumefantrine", "quantity": 2, "amount": "7500"}]})

    def test_a_claim_is_drafted_submitted_cut_and_paid(self):
        c = self.draft()
        self.assertEqual((c["total"], c["status"], c["currency"]), ("40000.00", "draft", "TZS"))
        self.assertRegex(c["number"], r"^CLM-\d{4}-00001$")
        with self.assertRaises(Conflict) as twice:
            self.draft()
        self.assertEqual(twice.exception.code, "visit_claimed_already")
        c = self.do("claim.change", {"id": c["id"], "items": [{"description": "Consultation", "amount": "20000"},
                                                               {"description": "Malaria test", "amount": "5000"}]})
        self.assertEqual(c["total"], "25000.00")
        with self.assertRaises(Conflict):
            self.do("claim.decide", {"id": c["id"], "approved": "25000"})
        self.do("claim.submit", {"id": c["id"]})
        with self.assertRaises(Conflict) as fixed:
            self.do("claim.change", {"id": c["id"], "items": [{"description": "More", "amount": "1"}]})
        self.assertEqual(fixed.exception.code, "claim_submitted")
        with self.assertRaises(Invalid) as why:
            self.do("claim.decide", {"id": c["id"], "approved": "20000"})
        self.assertEqual(why.exception.fields, {"note": "say_why_it_was_cut"})
        with self.assertRaises(Invalid) as much:
            self.do("claim.decide", {"id": c["id"], "approved": "30000"})
        self.assertEqual(much.exception.fields, {"approved": "more_than_claimed"})
        owed = self.do("owed", None)["items"]
        self.assertEqual((owed[0]["waiting"], owed[0]["waiting_amount"]), (1, "25000.00"))
        d = self.do("claim.decide", {"id": c["id"], "approved": "20000", "note": "Test not covered",
                                     "reference": "NH/77"})
        self.assertEqual((d["status"], d["approved"]), ("partly_approved", "20000.00"))
        self.assertEqual(self.do("owed", None)["items"][0]["to_be_paid_amount"], "20000.00")
        p = self.do("claim.paid", {"id": c["id"], "reference": "EFT-9981"})
        self.assertEqual(p["status"], "paid")
        self.assertEqual(self.do("owed", None)["items"], [])
        log = self.call("patients.record.accesses", {"id": self.amina["id"]}, self.boss, self.clinic)["items"]
        self.assertIn("insurance claim " + c["number"], [a["note"] for a in log])

    def test_a_rejected_claim_can_be_made_again(self):
        c = self.draft()
        self.do("claim.submit", {"id": c["id"]})
        r = self.do("claim.decide", {"id": c["id"], "approved": "0", "note": "Member number wrong"})
        self.assertEqual(r["status"], "rejected")
        with self.assertRaises(Conflict) as unpaid:
            self.do("claim.paid", {"id": c["id"], "reference": "x"})
        self.assertEqual(unpaid.exception.code, "claim_not_approved")
        self.assertEqual(self.draft()["status"], "draft")

    def test_cover_must_be_valid_on_the_day_of_the_visit(self):
        other = self.call("insurance.scheme.set", {"name": "Jubilee"}, self.boss, self.clinic)
        old = self.do("cover.add", {"patient": self.amina["id"], "scheme": other["id"], "member_number": "J-1",
                                    "valid_to": (date.today() - timedelta(days=3)).isoformat()}, "Rehema")
        with self.assertRaises(Conflict) as lapsed:
            self.do("claim.draft", {"visit": self.visit["id"], "cover": old["id"],
                                    "items": [{"description": "Consultation", "amount": "1"}]})
        self.assertEqual(lapsed.exception.code, "not_covered_that_day")
        with self.assertRaises(Conflict) as taken:
            self.do("cover.add", {"patient": self.amina["id"], "scheme": self.nhif["id"], "member_number": "nh-001"},
                    "Rehema")
        self.assertEqual(taken.exception.code, "member_number_taken")
        with self.assertRaises(Invalid) as backwards:
            self.do("cover.add", {"patient": self.amina["id"], "scheme": other["id"], "member_number": "J-2",
                                  "valid_from": "2026-05-01", "valid_to": "2026-04-01"}, "Rehema")
        self.assertEqual(backwards.exception.fields, {"valid_to": "ends_before_it_starts"})
        self.assertFalse(self.do("cover.end", {"id": self.cover["id"]}, "Rehema")["active"])
        with self.assertRaises(Conflict):
            self.draft()

    def test_who_may_do_what_and_other_places(self):
        with self.assertRaises(Forbidden):
            self.do("claim.draft", {"visit": self.visit["id"], "cover": self.cover["id"],
                                    "items": [{"description": "x", "amount": "1"}]}, "Rehema")
        with self.assertRaises(Forbidden):
            self.do("scheme.set", {"name": "Another"})
        with self.assertRaises(Invalid) as bad:
            self.do("claim.draft", {"visit": self.visit["id"], "cover": self.cover["id"],
                                    "items": [{"description": "x", "amount": "-5"}]})
        self.assertEqual(bad.exception.fields, {"items": "invalid_claim_item"})
        c = self.draft()
        other, there = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("insurance.claim.submit", {"id": c["id"]}, other, there)
        with self.assertRaises(NotFound):
            self.call("insurance.cover.list", {"patient": self.amina["id"]}, other, there)
