from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests

from support import PrescribingTestCase


class Layers(LayerTests):
    package = "siliconie.prescribing"


class Attacks(AttackTests):
    packages = ["prescribing"]


class Prescribing(PrescribingTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.clinic = self.owner("Daktari")
        self.staff = {}
        for name, role in (("Rehema", "receptionist"), ("Dr Ali", "clinician"), ("Dr Zawadi", "clinician"),
                           ("Pili", "pharmacist")):
            p = self.person(name)
            self.join(p, self.clinic)
            self.grant(p, role, self.clinic)
            self.staff[name] = p
        self.amina = self.call("patients.patient.register", {"name": "Amina Juma"}, self.staff["Rehema"],
                               self.clinic)
        self.call("patients.record.set", {"id": self.amina["id"], "allergies": [
            {"substance": "Penicillin", "severity": "severe"}]}, self.staff["Dr Ali"], self.clinic)
        self.visit = self.call("visits.visit.start", {"patient": self.amina["id"]}, self.staff["Rehema"],
                               self.clinic)
        self.call("visits.visit.call", {"id": self.visit["id"]}, self.staff["Dr Ali"], self.clinic)

    def do(self, op, data, who="Dr Ali"):
        return self.call(f"prescribing.{op}", data, self.staff[who] if who in self.staff else who, self.clinic)

    def write(self, items=None, **extra):
        return self.do("prescription.write", {"visit": self.visit["id"], "items": items or [
            {"medicine": "Paracetamol", "strength": "500 mg", "per_dose": 2, "times_a_day": 3, "days": 5,
             "instructions": "After food"}], **extra})

    def test_a_prescription_is_written_at_the_visit_and_handed_out_in_parts(self):
        rx = self.write([{"medicine": "Paracetamol", "strength": "500 mg", "per_dose": 2, "times_a_day": 3,
                          "days": 5}, {"medicine": "ORS", "form": "sachet", "quantity": 4},
                         {"medicine": "Cough syrup", "form": "syrup", "times_a_day": 3, "days": 5}])
        self.assertRegex(rx["number"], r"^RX-\d{4}-00001$")
        self.assertEqual([i["quantity"] for i in rx["items"]], [30, 4, 1])
        self.assertEqual([x["id"] for x in self.do("waiting", None, "Pili")["items"]], [rx["id"]])
        part = self.do("prescription.dispense", {"id": rx["id"], "lines": [{"item": 0, "quantity": "20"},
                                                                          {"item": 1, "quantity": 4}]}, "Pili")
        self.assertEqual((part["status"], part["items"][0]["dispensed"]), ("part_dispensed", 20))
        with self.assertRaises(Invalid) as much:
            self.do("prescription.dispense", {"id": rx["id"], "lines": [{"item": 0, "quantity": 11}]}, "Pili")
        self.assertEqual(much.exception.fields, {"lines": "more_than_prescribed"})
        with self.assertRaises(Conflict) as late:
            self.do("prescription.cancel", {"id": rx["id"], "reason": "x"})
        self.assertEqual(late.exception.code, "prescription_handed_out")
        done = self.do("prescription.dispense", {"id": rx["id"], "lines": [{"item": 0, "quantity": 10},
                                                                          {"item": 2, "quantity": 1}]}, "Pili")
        self.assertEqual(done["status"], "dispensed")
        self.assertEqual(self.do("waiting", None, "Pili")["items"], [])
        log = self.call("patients.record.accesses", {"id": self.amina["id"]}, self.boss, self.clinic)["items"]
        self.assertIn(f"dispensed {rx['number']}", [a["note"] for a in log])

    def test_a_medicine_matching_an_allergy_needs_a_reason(self):
        pen = [{"medicine": "Benzathine penicillin", "form": "injection", "route": "injection", "quantity": 1}]
        self.assertEqual(self.do("allergies.check", {"visit": self.visit["id"],
                                                     "medicines": ["Benzathine penicillin"]})["matches"],
                         ["Penicillin (severe)"])
        with self.assertRaises(Conflict) as allergic:
            self.write(pen)
        self.assertEqual(allergic.exception.code, "allergy_on_record")
        rx = self.write(pen, override="Tested negative on skin test today")
        self.assertEqual(rx["allergy_override"], "Tested negative on skin test today")
        self.assertEqual(self.write()["allergy_override"], "")

    def test_only_the_clinician_seeing_the_patient_writes(self):
        with self.assertRaises(Forbidden) as other:
            self.do("prescription.write", {"visit": self.visit["id"], "items": [{"medicine": "X", "quantity": 1}]},
                    "Dr Zawadi")
        self.assertEqual(other.exception.code, "not_your_visit")
        with self.assertRaises(Forbidden):
            self.do("prescription.write", {"visit": self.visit["id"], "items": []}, "Pili")
        for items, code in [([], "invalid_prescription_item"), ([{"medicine": "X"}], "say_how_much"),
                            ([{"medicine": "X", "form": "potion", "quantity": 1}], "invalid_prescription_item"),
                            ([{"medicine": "X", "quantity": -2}], "invalid_prescription_item")]:
            with self.assertRaises(Invalid) as bad:
                self.do("prescription.write", {"visit": self.visit["id"], "items": items})
            self.assertEqual(bad.exception.fields, {"items": code})

    def test_medicines_from_inventory_come_out_of_stock(self):
        made = self.call("inventory.item.create", {"title": "Paracetamol 500 mg", "base_price": "50",
                                                   "tracked": True, "opening": "100"}, self.boss, self.clinic)
        self.call("inventory.item.publish", {"id": made["id"]}, self.boss, self.clinic)
        variant = made["variants"][0]["id"]
        rx = self.write([{"medicine": "Paracetamol", "strength": "500 mg", "per_dose": 2, "times_a_day": 3,
                          "days": 5, "variant": variant}])
        self.do("prescription.dispense", {"id": rx["id"], "lines": [{"item": 0, "quantity": 30}]}, "Pili")
        shown = self.call("inventory.item.show", {"id": made["id"]}, self.boss, self.clinic)
        self.assertEqual(float(shown["variants"][0]["on_hand"]), 70)

    def test_a_linked_patient_sees_their_prescriptions_and_another_place_sees_nothing(self):
        person = self.person("Amina")
        self.call("patients.patient.link", {"id": self.amina["id"], "person": str(person.id)}, self.staff["Rehema"],
                  self.clinic)
        rx = self.write()
        mine = self.call("prescribing.mine.list", None, person, self.clinic, audience="member")["items"]
        self.assertEqual((len(mine), mine[0]["items"][0]["medicine"]), (1, "Paracetamol"))
        other, there = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("prescribing.prescription.show", {"id": rx["id"]}, other, there)
        self.do("prescription.cancel", {"id": rx["id"], "reason": "Wrong patient"})
        self.assertEqual(self.call("prescribing.mine.list", None, person, self.clinic, audience="member")["items"],
                         [])
