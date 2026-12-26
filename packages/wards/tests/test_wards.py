from datetime import timedelta

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.wards.infrastructure import models as m

from support import WardsTestCase


class Layers(LayerTests):
    package = "siliconie.wards"


class Attacks(AttackTests):
    packages = ["wards"]


class Wards(WardsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.clinic = self.owner("Daktari")
        self.staff = {}
        for name, role in (("Rehema", "receptionist"), ("Dr Ali", "clinician"), ("Neema", "nurse")):
            p = self.person(name)
            self.join(p, self.clinic)
            self.grant(p, role, self.clinic)
            self.staff[name] = p
        self.beds = {}
        for name, sex, nightly, labels in (("Female ward", "female", "20000", ["F1", "F2"]),
                                           ("Male ward", "male", "15000", ["M1"]),
                                           ("Private", "any", "50000", ["P1"])):
            w = self.boss_do("ward.set", {"name": name, "sex": sex, "nightly": nightly})
            for b in self.boss_do("bed.add", {"ward": w["id"], "labels": labels})["items"]:
                self.beds[b["label"]] = b["id"]
        self.amina = self.call("patients.patient.register", {"name": "Amina Juma", "sex": "female"},
                               self.staff["Rehema"], self.clinic)
        self.visit = self.call("visits.visit.start", {"patient": self.amina["id"]}, self.staff["Rehema"],
                               self.clinic)

    def boss_do(self, op, data):
        return self.call(f"wards.{op}", data, self.boss, self.clinic)

    def do(self, op, data, who="Dr Ali"):
        return self.call(f"wards.{op}", data, self.staff[who], self.clinic)

    def admit(self, bed="F1", visit=None):
        return self.do("admission.admit", {"visit": (visit or self.visit)["id"], "bed": self.beds[bed],
                                           "reason": "Severe malaria"})

    def bed_status(self, label):
        return m.Bed.objects.get(id=self.beds[label]).status

    def test_a_patient_is_admitted_moved_seen_on_rounds_and_discharged(self):
        a = self.admit()
        self.assertEqual((a["number"][:4], a["status"], a["ward_name"], a["bed_label"]),
                         ("ADM-", "admitted", "Female ward", "F1"))
        self.assertEqual(self.bed_status("F1"), "occupied")
        board = self.do("admission.list", {}, "Rehema")["items"]
        self.assertEqual([(x["patient_name"], x["bed_label"]) for x in board], [("Amina Juma", "F1")])
        self.assertNotIn("reason", board[0])
        moved = self.do("admission.move", {"id": a["id"], "bed": self.beds["F2"], "reason": "Nearer the desk"},
                        "Neema")
        self.assertEqual((moved["bed_label"], len(moved["moves"])), ("F2", 2))
        self.assertEqual((self.bed_status("F1"), self.bed_status("F2")), ("cleaning", "occupied"))
        self.do("admission.round", {"id": a["id"], "note": "Afebrile, eating", "plan": "Oral treatment"})
        shown = self.do("admission.show", {"id": a["id"]}, "Neema")
        self.assertEqual([r["note"] for r in shown["rounds"]], ["Afebrile, eating"])
        done = self.do("admission.discharge", {"id": a["id"], "outcome": "home", "summary": "Treated, well"})
        self.assertEqual((done["status"], done["outcome"]), ("discharged", "home"))
        self.assertEqual(done["charges"]["lines"], [{"description": "Bed, Female ward", "quantity": 1,
                                                     "amount": "20000.00"}])
        self.assertEqual(self.bed_status("F2"), "cleaning")
        self.do("bed.status", {"id": self.beds["F2"], "status": "free"}, "Neema")
        self.assertEqual(self.bed_status("F2"), "free")
        with self.assertRaises(Conflict) as late:
            self.do("admission.round", {"id": a["id"], "note": "Too late"})
        self.assertEqual(late.exception.code, "not_on_the_ward")
        census = self.do("census.show", {}, "Rehema")
        self.assertEqual((census["in_beds"], census["admitted_today"], census["discharged_today"],
                          census["average_stay"]), (0, 1, 1, 1.0))

    def test_nights_are_counted_where_the_place_is_and_charged_per_ward(self):
        a = self.admit()
        start = timezone.now() - timedelta(days=3)
        row = m.Admission.objects.get(id=a["id"])
        row.moves[0]["at"] = start.isoformat()
        m.Admission.objects.filter(id=a["id"]).update(moves=row.moves, admitted_at=start)
        self.do("admission.move", {"id": a["id"], "bed": self.beds["P1"]})
        row = m.Admission.objects.get(id=a["id"])
        row.moves[1]["at"] = (timezone.now() - timedelta(days=1)).isoformat()
        m.Admission.objects.filter(id=a["id"]).update(moves=row.moves)
        charges = self.do("admission.charges", {"id": a["id"]}, "Rehema")
        self.assertEqual((charges["nights"], charges["total"], charges["currency"]), (3, "90000.00", "TZS"))
        self.assertEqual([(x["description"], x["quantity"]) for x in charges["lines"]],
                         [("Bed, Female ward", 2), ("Bed, Private", 1)])

    def test_beds_and_admissions_follow_the_rules(self):
        a = self.admit()
        with self.assertRaises(Conflict) as twice:
            self.admit("F2")
        self.assertEqual(twice.exception.code, "already_admitted")
        bibi = self.call("patients.patient.register", {"name": "Bibi"}, self.staff["Rehema"], self.clinic)
        other = self.call("visits.visit.start", {"patient": bibi["id"]}, self.staff["Rehema"], self.clinic)
        with self.assertRaises(Conflict) as taken:
            self.admit("F1", other)
        self.assertEqual(taken.exception.code, "bed_not_free")
        with self.assertRaises(Conflict) as wrong:
            self.do("admission.move", {"id": a["id"], "bed": self.beds["M1"]})
        self.assertEqual(wrong.exception.code, "wrong_ward_for_patient")
        with self.assertRaises(Conflict) as busy:
            self.do("bed.status", {"id": self.beds["F1"], "status": "closed"})
        self.assertEqual(busy.exception.code, "bed_occupied")
        female = self.boss_do("ward.list", {})["items"][0]
        with self.assertRaises(Conflict) as full:
            self.boss_do("ward.set", {"id": female["id"], "active": False})
        self.assertEqual(full.exception.code, "ward_has_patients")
        with self.assertRaises(Conflict) as label:
            self.boss_do("bed.add", {"ward": female["id"], "labels": ["f1"]})
        self.assertEqual(label.exception.code, "bed_label_taken")
        with self.assertRaises(Invalid) as bad:
            self.do("admission.discharge", {"id": a["id"], "outcome": "cured", "summary": "x"})
        self.assertEqual(bad.exception.fields, {"outcome": "invalid_discharge_outcome"})
        mistake = self.admit("M1", other)
        self.do("admission.cancel", {"id": mistake["id"], "reason": "Wrong patient"})
        self.assertEqual(self.bed_status("M1"), "free")
        self.do("admission.round", {"id": a["id"], "note": "Stable"})
        with self.assertRaises(Conflict) as rounds:
            self.do("admission.cancel", {"id": a["id"], "reason": "Oops"})
        self.assertEqual(rounds.exception.code, "admission_has_rounds")
        census = self.do("census.show", {}, "Rehema")
        wards = {w["name"]: w for w in census["wards"]}
        self.assertEqual((wards["Female ward"]["occupied"], wards["Female ward"]["occupancy"], census["in_beds"],
                          census["admitted_today"]), (1, 50.0, 1, 1))

    def test_who_may_do_what_patients_and_other_places(self):
        a = self.admit()
        with self.assertRaises(Forbidden):
            self.do("admission.show", {"id": a["id"]}, "Rehema")
        with self.assertRaises(Forbidden):
            self.do("ward.set", {"name": "New"}, "Neema")
        person = self.person("Amina")
        self.call("patients.patient.link", {"id": self.amina["id"], "person": str(person.id)},
                  self.staff["Rehema"], self.clinic)
        self.do("admission.round", {"id": a["id"], "note": "Private note"})
        mine = self.call("wards.mine.list", None, person, self.clinic, audience="member")["items"]
        self.assertEqual((mine[0]["bed_label"], mine[0]["summary"]), ("F1", ""))
        self.assertNotIn("rounds", mine[0])
        self.do("admission.discharge", {"id": a["id"], "outcome": "home", "summary": "Go home and rest"})
        mine = self.call("wards.mine.list", None, person, self.clinic, audience="member")["items"]
        self.assertEqual(mine[0]["summary"], "Go home and rest")
        log = self.call("patients.record.accesses", {"id": self.amina["id"]}, self.boss, self.clinic)["items"]
        self.assertTrue(any("admission" in x["note"] for x in log))
        other, there = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("wards.admission.show", {"id": a["id"]}, other, there)
