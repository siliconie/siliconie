from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests

from support import VisitsTestCase


class Layers(LayerTests):
    package = "siliconie.visits"


class Attacks(AttackTests):
    packages = ["visits"]


class Visiting(VisitsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.clinic = self.owner("Daktari")
        self.staff = {}
        for name, role in (("Rehema", "receptionist"), ("Neema", "nurse"), ("Dr Ali", "clinician"),
                           ("Dr Zawadi", "clinician")):
            p = self.person(name)
            self.join(p, self.clinic)
            self.grant(p, role, self.clinic)
            self.staff[name] = p
        self.amina = self.call("patients.patient.register", {"name": "Amina Juma", "sex": "female"},
                               self.staff["Rehema"], self.clinic)

    def do(self, op, data, who):
        return self.call(f"visits.{op}", data, self.staff[who], self.clinic)

    def test_a_visit_goes_from_the_queue_through_triage_to_discharge(self):
        v = self.do("visit.start", {"patient": self.amina["id"], "complaint": "Fever for three days"}, "Rehema")
        self.assertRegex(v["number"], r"^V-\d{4}-00001$")
        self.assertEqual(v["status"], "waiting")
        with self.assertRaises(Conflict) as twice:
            self.do("visit.start", {"patient": self.amina["id"]}, "Rehema")
        self.assertEqual(twice.exception.code, "visit_already_open")
        t = self.do("visit.triage", {"id": v["id"], "vitals": {"temperature": "38.6", "pulse": 112,
                                                                "systolic": 118, "diastolic": 76,
                                                                "weight": 64, "height": 160}}, "Neema")
        self.assertEqual((t["status"], t["flags"], t["bmi"]), ("triaged", ["temperature high", "pulse high"], 25.0))
        with self.assertRaises(Forbidden):
            self.do("visit.call", {"id": v["id"]}, "Neema")
        self.do("visit.call", {"id": v["id"]}, "Dr Ali")
        with self.assertRaises(Conflict) as taken:
            self.do("visit.write", {"id": v["id"], "plan": "x"}, "Dr Zawadi")
        self.assertEqual(taken.exception.code, "visit_with_another_clinician")
        with self.assertRaises(Invalid) as needs:
            self.do("visit.close", {"id": v["id"], "outcome": "home"}, "Dr Ali")
        self.assertEqual(needs.exception.fields, {"diagnoses": "diagnosis_needed"})
        w = self.do("visit.write", {"id": v["id"], "examination": "Febrile, chest clear", "plan": "Malaria test",
                                    "diagnoses": [{"code": "b54", "name": "Malaria, unspecified"},
                                                  {"name": "Dehydration"}]}, "Dr Ali")
        self.assertEqual([d["primary"] for d in w["diagnoses"]], [True, False])
        self.assertEqual(w["diagnoses"][0]["code"], "B54")
        done = self.do("visit.close", {"id": v["id"], "outcome": "home", "note": "Review in 3 days"}, "Dr Ali")
        self.assertEqual((done["status"], done["outcome"]), ("closed", "home"))
        with self.assertRaises(Conflict) as closed:
            self.do("visit.write", {"id": v["id"], "plan": "changed"}, "Dr Ali")
        self.assertEqual(closed.exception.code, "visit_closed")
        more = self.do("visit.addendum", {"id": v["id"], "text": "Malaria test positive"}, "Dr Ali")
        self.assertEqual((more["plan"], more["addenda"][0]["text"]), ("Malaria test", "Malaria test positive"))
        log = self.call("patients.record.accesses", {"id": self.amina["id"]}, self.boss, self.clinic)["items"]
        self.assertIn("addendum on " + v["number"], [a["note"] for a in log])

    def test_the_queue_puts_emergencies_first_then_by_arrival(self):
        others = [self.call("patients.patient.register", {"name": n}, self.staff["Rehema"], self.clinic)
                  for n in ("Baraka", "Chausiku")]
        first = self.do("visit.start", {"patient": self.amina["id"]}, "Rehema")
        second = self.do("visit.start", {"patient": others[0]["id"], "priority": "urgent"}, "Rehema")
        third = self.do("visit.start", {"patient": others[1]["id"], "kind": "emergency"}, "Rehema")
        self.assertEqual(third["priority"], "emergency")
        q = [x["id"] for x in self.do("queue", None, "Rehema")["items"]]
        self.assertEqual(q, [third["id"], second["id"], first["id"]])
        self.do("visit.cancel", {"id": first["id"], "reason": "Went home"}, "Rehema")
        self.assertEqual(len(self.do("queue", None, "Rehema")["items"]), 2)

    def test_vital_signs_that_cannot_be_right_are_refused(self):
        v = self.do("visit.start", {"patient": self.amina["id"]}, "Rehema")
        for vitals, code in [({"temperature": 55}, "vital_out_of_range"), ({"pulse": "fast"}, "invalid_vitals"),
                             ({"colour": 3}, "invalid_vitals"), ({"systolic": 80, "diastolic": 90},
                                                                  "vital_out_of_range"), ({}, "invalid_vitals")]:
            with self.assertRaises(Invalid) as bad:
                self.do("visit.triage", {"id": v["id"], "vitals": vitals}, "Neema")
            self.assertEqual(bad.exception.fields, {"vitals": code})
        with self.assertRaises(Invalid) as two:
            self.do("visit.call", {"id": v["id"]}, "Dr Ali")
            self.do("visit.write", {"id": v["id"], "diagnoses": [{"name": "A", "primary": True},
                                                                 {"name": "B", "primary": True}]}, "Dr Ali")
        self.assertEqual(two.exception.fields, {"diagnoses": "one_primary_diagnosis"})

    def test_a_linked_patient_sees_their_finished_visits(self):
        person = self.person("Amina")
        self.call("patients.patient.link", {"id": self.amina["id"], "person": str(person.id)}, self.staff["Rehema"],
                  self.clinic)
        v = self.do("visit.start", {"patient": self.amina["id"]}, "Rehema")
        self.do("visit.call", {"id": v["id"]}, "Dr Ali")
        self.do("visit.write", {"id": v["id"], "plan": "Rest", "diagnoses": [{"code": "J06.9", "name": "Cold"}]},
                "Dr Ali")
        self.assertEqual(self.call("visits.mine.list", None, person, self.clinic, audience="member")["items"], [])
        self.do("visit.close", {"id": v["id"], "outcome": "home"}, "Dr Ali")
        mine = self.call("visits.mine.list", None, person, self.clinic, audience="member")["items"]
        self.assertEqual((len(mine), mine[0]["plan"]), (1, "Rest"))
        self.assertNotIn("examination", mine[0])

    def test_another_place_cannot_see_the_visit_or_start_one_for_its_patients(self):
        v = self.do("visit.start", {"patient": self.amina["id"]}, "Rehema")
        other, there = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("visits.visit.show", {"id": v["id"]}, other, there)
        with self.assertRaises(NotFound):
            self.call("visits.visit.start", {"patient": self.amina["id"]}, other, there)

    def test_a_visit_starts_from_a_booking_and_the_booking_is_done(self):
        from datetime import timedelta

        from django.utils import timezone

        person = self.person("Amina")
        self.call("patients.patient.link", {"id": self.amina["id"], "person": str(person.id)}, self.staff["Rehema"],
                  self.clinic)
        doctor = self.call("bookings.resource.set", {"name": "Dr Ali", "kind": "person", "hours": [
            {"day": d, "start": "00:00", "end": "23:59"} for d in range(7)]}, self.boss, self.clinic)
        consult = self.call("bookings.service.set", {"name": "Consultation", "minutes": 30,
                                                     "resources": [doctor["id"]]}, self.boss, self.clinic)

        def book(hours, who=person):
            at = (timezone.now() + timedelta(hours=hours)).replace(minute=0, second=0, microsecond=0)
            return self.call("bookings.booking.make", {"service": consult["id"], "starts_at": at.isoformat(),
                                                       "person": str(who.id)}, self.boss, self.clinic)

        booked = book(1)
        v = self.do("visit.start", {"booking": booked["id"], "complaint": "Cough"}, "Rehema")
        self.assertEqual((v["patient"], v["booking"]), (self.amina["id"], booked["id"]))
        shown = self.call("bookings.booking.show", {"id": booked["id"]}, self.boss, self.clinic)
        self.assertEqual(shown["status"], "done")
        self.do("visit.call", {"id": v["id"]}, "Dr Ali")
        self.do("visit.close", {"id": v["id"], "outcome": "left"}, "Dr Ali")
        later = book(48)
        with self.assertRaises(Conflict) as far:
            self.call("visits.visit.start", {"booking": later["id"]}, self.staff["Rehema"], self.clinic)
        self.assertEqual(far.exception.code, "booking_not_today")
        self.assertEqual(self.call("visits.history", {"patient": self.amina["id"]}, self.staff["Dr Ali"],
                                   self.clinic)["items"][0]["id"], v["id"])  # the refused visit was not kept
        stranger = self.person("Someone")
        theirs = book(2, stranger)
        with self.assertRaises(Invalid) as nobody:
            self.do("visit.start", {"booking": theirs["id"]}, "Rehema")
        self.assertEqual(nobody.exception.fields, {"patient": "patient_needed"})
        with self.assertRaises(Invalid) as wrong:
            self.do("visit.start", {"booking": theirs["id"], "patient": self.amina["id"]}, "Rehema")
        self.assertEqual(wrong.exception.fields, {"booking": "booking_for_someone_else"})
        other, there = self.owner("Other")
        with self.assertRaises(Invalid) as elsewhere:
            self.call("visits.visit.start", {"booking": theirs["id"]}, other, there)
        self.assertEqual(elsewhere.exception.fields, {"booking": "unknown_booking"})
