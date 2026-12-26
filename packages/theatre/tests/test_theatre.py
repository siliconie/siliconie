from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.theatre.domain.entities import CHECKLIST

from support import TheatreTestCase

DAR = ZoneInfo("Africa/Dar_es_Salaam")


def ok(phase, **changed):
    return {item: "yes" for item in CHECKLIST[phase]} | changed


class Layers(LayerTests):
    package = "siliconie.theatre"


class Attacks(AttackTests):
    packages = ["theatre"]


class Theatre(TheatreTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.clinic = self.owner("Daktari")
        self.staff = {}
        for name, role in (("Rehema", "receptionist"), ("Dr Ali", "clinician"), ("Neema", "nurse")):
            p = self.person(name)
            self.join(p, self.clinic)
            self.grant(p, role, self.clinic)
            self.staff[name] = p
        self.one = self.call("theatre.room.set", {"name": "Theatre 1"}, self.boss, self.clinic)
        self.two = self.call("theatre.room.set", {"name": "Theatre 2"}, self.boss, self.clinic)
        self.amina = self.call("patients.patient.register", {"name": "Amina Juma", "sex": "female"},
                               self.staff["Rehema"], self.clinic)
        self.visit = self.call("visits.visit.start", {"patient": self.amina["id"]}, self.staff["Rehema"],
                               self.clinic)
        self.day = timezone.localdate(timezone=DAR) + timedelta(days=1)

    def at(self, hour, minute=0):
        return datetime.combine(self.day, time(hour, minute), DAR)

    def do(self, op, data, who="Dr Ali"):
        return self.call(f"theatre.{op}", data, self.staff[who], self.clinic)

    def book(self, hour=9, minute=0, room=None, **extra):
        return self.do("operation.book", {"visit": self.visit["id"], "theatre": (room or self.one)["id"],
                                          "procedure": "Appendicectomy", "scheduled_at": self.at(hour, minute),
                                          **extra})

    def test_an_operation_goes_from_the_list_through_the_checklist_to_its_record(self):
        o = self.book(code="0DTJ")
        self.assertEqual((o["number"][:3], o["status"], o["surgeon"]),
                         ("OP-", "booked", str(self.staff["Dr Ali"].id)))
        listed = self.do("list.show", {"day": self.day}, "Rehema")["items"]
        self.assertEqual([(x["patient_name"], x["procedure"]) for x in listed], [("Amina Juma", "Appendicectomy")])
        self.assertNotIn("record", listed[0])
        self.assertEqual(self.do("operation.sign_in", {"id": o["id"], "answers": ok("sign_in", site_marked="na")},
                                 "Neema")["status"], "checked_in")
        self.assertEqual(self.do("operation.time_out", {"id": o["id"], "answers": ok("time_out")},
                                 "Neema")["status"], "in_theatre")
        done = self.do("operation.finish", {"id": o["id"], "answers": ok("sign_out", specimens_labelled="na"),
                                            "anaesthesia": "general", "performed": "Open appendicectomy",
                                            "findings": "Inflamed appendix", "blood_loss_ml": 50})
        self.assertEqual((done["status"], done["record"]["blood_loss_ml"], sorted(done["checks"])),
                         ("finished", 50, ["sign_in", "sign_out", "time_out"]))
        with self.assertRaises(Conflict) as again:
            self.do("operation.cancel", {"id": o["id"], "reason": "x"})
        self.assertEqual(again.exception.code, "operation_done")
        noted = self.do("operation.addendum", {"id": o["id"], "note": "Drain removed day 2"})
        self.assertEqual((noted["record"]["findings"], noted["addenda"][0]["note"]),
                         ("Inflamed appendix", "Drain removed day 2"))
        figures = self.do("figures.show", {"first": self.day - timedelta(days=2), "last": self.day}, "Rehema")
        self.assertEqual((figures["finished"], figures["by_urgency"]["elective"], figures["started_on_time"]),
                         (1, 1, 100.0))

    def test_the_checklist_stops_the_patient_until_it_is_put_right(self):
        o = self.book()
        with self.assertRaises(Conflict) as early:
            self.do("operation.time_out", {"id": o["id"], "answers": ok("time_out")})
        self.assertEqual(early.exception.code, "not_signed_in")
        with self.assertRaises(Conflict) as failed:
            self.do("operation.sign_in", {"id": o["id"], "answers": ok("sign_in", consent_signed="no")})
        self.assertEqual(failed.exception.code, "safety_check_failed")
        self.assertEqual(self.do("operation.show", {"id": o["id"]})["status"], "booked")
        with self.assertRaises(Invalid) as missing:
            self.do("operation.sign_in", {"id": o["id"], "answers": {"identity_confirmed": "yes"}})
        self.assertEqual(missing.exception.fields, {"answers": "answer_every_check"})
        with self.assertRaises(Invalid):
            self.do("operation.sign_in", {"id": o["id"], "answers": ok("sign_in", consent_signed="na")})
        with self.assertRaises(Conflict) as not_started:
            self.do("operation.finish", {"id": o["id"], "answers": ok("sign_out"), "anaesthesia": "local",
                                         "performed": "x", "findings": "y"})
        self.assertEqual(not_started.exception.code, "not_in_theatre")
        self.do("operation.sign_in", {"id": o["id"], "answers": ok("sign_in")})
        self.do("operation.time_out", {"id": o["id"], "answers": ok("time_out")})
        with self.assertRaises(Conflict) as under_way:
            self.do("operation.cancel", {"id": o["id"], "reason": "Changed mind"})
        self.assertEqual(under_way.exception.code, "operation_under_way")

    def test_a_theatre_takes_one_operation_at_a_time_except_emergencies(self):
        first = self.book(9)
        with self.assertRaises(Conflict) as clash:
            self.book(9, 30)
        self.assertEqual(clash.exception.code, "theatre_booked_then")
        self.book(9, 30, room=self.two)
        self.assertEqual(self.book(9, 30, urgency="emergency")["urgency"], "emergency")
        listed = self.do("list.show", {"day": self.day, "theatre": self.one["id"]})["items"]
        self.assertEqual([x["urgency"] for x in listed], ["emergency", "elective"])
        self.do("operation.reschedule", {"id": first["id"], "scheduled_at": self.at(13)})
        self.assertEqual(self.book(10, 30)["status"], "booked")
        cancelled = self.do("operation.cancel", {"id": first["id"], "reason": "Patient unfit"})
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(self.book(13)["status"], "booked")

    def test_who_may_do_what_patients_and_other_places(self):
        o = self.book()
        with self.assertRaises(Forbidden):
            self.do("operation.show", {"id": o["id"]}, "Rehema")
        with self.assertRaises(Forbidden):
            self.call("theatre.operation.book", {
                "visit": self.visit["id"], "theatre": self.one["id"], "procedure": "x",
                "scheduled_at": self.at(11)}, self.staff["Neema"], self.clinic)
        person = self.person("Amina")
        self.call("patients.patient.link", {"id": self.amina["id"], "person": str(person.id)},
                  self.staff["Rehema"], self.clinic)
        mine = self.call("theatre.mine.list", None, person, self.clinic, audience="member")["items"]
        self.assertEqual((mine[0]["procedure"], mine[0]["status"]), ("Appendicectomy", "booked"))
        self.assertNotIn("record", mine[0])
        other, there = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("theatre.operation.show", {"id": o["id"]}, other, there)
