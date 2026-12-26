from datetime import timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from siliconie.immunisations.application import giving
from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests

from support import ImmunisationsTestCase

DAR = ZoneInfo("Africa/Dar_es_Salaam")


class Layers(LayerTests):
    package = "siliconie.immunisations"


class Attacks(AttackTests):
    packages = ["immunisations"]


class Immunisations(ImmunisationsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.clinic = self.owner("Daktari")
        self.staff = {}
        for name, role in (("Rehema", "receptionist"), ("Neema", "nurse")):
            p = self.person(name)
            self.join(p, self.clinic)
            self.grant(p, role, self.clinic)
            self.staff[name] = p
        self.today = timezone.localdate(timezone=DAR)
        self.born = self.today - timedelta(weeks=11)
        self.baby = self.call("patients.patient.register", {"name": "Zuri", "sex": "female",
                                                            "date_of_birth": self.born}, self.boss, self.clinic)
        self.bcg = self.boss_do("vaccine.set", {"code": "bcg", "name": "BCG", "weeks": [0]})
        self.penta = self.boss_do("vaccine.set", {"code": "PENTA", "name": "Pentavalent", "weeks": [6, 10, 14]})

    def boss_do(self, op, data):
        return self.call(f"immunisations.{op}", data, self.boss, self.clinic)

    def do(self, op, data, who="Neema"):
        return self.call(f"immunisations.{op}", data, self.staff[who], self.clinic)

    def give(self, vaccine, on, **extra):
        return self.do("dose.give", {"patient": self.baby["id"], "vaccine": vaccine["id"], "given_on": on, **extra})

    def test_a_card_shows_each_dose_given_overdue_due_or_upcoming(self):
        self.assertEqual(self.bcg["code"], "BCG")
        self.give(self.bcg, self.born, site="left_arm", batch="B-12")
        self.give(self.penta, self.born + timedelta(weeks=6))
        card = self.do("card.show", {"patient": self.baby["id"]}, "Rehema")
        states = [(r["code"], r["dose"], r["status"]) for r in card["schedule"]]
        self.assertEqual(states, [("BCG", 1, "given"), ("PENTA", 1, "given"), ("PENTA", 2, "overdue"),
                                  ("PENTA", 3, "upcoming")])
        self.assertEqual((card["overdue"], card["next"]), (1, str(self.born + timedelta(weeks=10))))
        due = self.do("due.list", {"within": 7}, "Rehema")["items"]
        self.assertEqual([(d["patient_name"], [x["dose"] for x in d["doses"]]) for d in due], [("Zuri", [2])])
        figures = self.do("figures.show", {"first": self.born}, "Rehema")
        self.assertEqual((figures["on_schedule"], figures["behind"], figures["up_to_date_rate"]), (1, 1, 0.0))
        self.assertEqual(figures["by_vaccine"], {"BCG": 1, "PENTA": 1})

    def test_doses_go_in_order_and_four_weeks_apart_and_only_the_last_is_voided(self):
        first = self.give(self.penta, self.born + timedelta(weeks=6))
        with self.assertRaises(Conflict) as soon:
            self.give(self.penta, self.born + timedelta(weeks=8))
        self.assertEqual(soon.exception.code, "too_soon_after_last_dose")
        second = self.give(self.penta, self.born + timedelta(weeks=10))
        self.assertEqual(second["dose"], 2)
        with self.assertRaises(Conflict) as later:
            self.do("dose.void", {"id": first["id"], "reason": "Wrong child"})
        self.assertEqual(later.exception.code, "later_dose_given")
        voided = self.do("dose.void", {"id": second["id"], "reason": "Recorded twice"})
        self.assertEqual(voided["status"], "voided")
        self.assertEqual(self.give(self.penta, self.born + timedelta(weeks=10))["dose"], 2)
        self.give(self.bcg, self.born)
        with self.assertRaises(Conflict) as done:
            self.give(self.bcg, self.today)
        self.assertEqual(done.exception.code, "every_dose_given")
        with self.assertRaises(Invalid) as future:
            self.give(self.penta, self.today + timedelta(days=2))
        self.assertEqual(future.exception.fields, {"given_on": "not_a_likely_date"})
        with self.assertRaises(Invalid) as weeks:
            self.boss_do("vaccine.set", {"code": "OPV", "name": "Polio", "weeks": [10, 6]})
        self.assertEqual(weeks.exception.fields, {"weeks": "invalid_dose_weeks"})
        with self.assertRaises(Conflict) as taken:
            self.boss_do("vaccine.set", {"code": "BCG", "name": "Again", "weeks": [0]})
        self.assertEqual(taken.exception.code, "vaccine_code_taken")

    def test_reminders_go_to_whoever_the_record_is_linked_to_while_a_dose_is_still_due(self):
        nobody = self.call("patients.patient.register", {"name": "Old", "sex": "male"}, self.boss, self.clinic)
        with self.assertRaises(Conflict) as born:
            self.do("patient.enrol", {"patient": nobody["id"]})
        self.assertEqual(born.exception.code, "date_of_birth_needed")
        self.do("patient.enrol", {"patient": self.baby["id"]})
        place = self.clinic["id"]
        with system_context(place) as ctx:
            self.assertEqual(giving.remind(ctx, self.baby["id"], self.penta["id"], 3), "nobody")
        mother = self.person("Mama Zuri")
        self.call("patients.patient.link", {"id": self.baby["id"], "person": str(mother.id)}, self.boss, self.clinic)
        with self.captureOnCommitCallbacks(execute=True):
            with system_context(place) as ctx:
                self.assertEqual(giving.remind(ctx, self.baby["id"], self.penta["id"], 3), "sent")
        self.settle()
        inbox = self.call("notifications.inbox.list", {}, mother, audience="member")["items"]
        self.assertIn("Zuri is due for Pentavalent dose 3", [n["title"] for n in inbox])
        self.give(self.bcg, self.born)
        with system_context(place) as ctx:
            self.assertEqual(giving.remind(ctx, self.baby["id"], self.bcg["id"], 1), "given")
        mine = self.call("immunisations.mine.list", None, mother, self.clinic, audience="member")["items"]
        self.assertEqual(mine[0]["name"], "Zuri")
        self.assertNotIn("batch", str(mine[0]))

    def test_who_may_do_what_and_other_places(self):
        with self.assertRaises(Forbidden):
            self.do("dose.give", {"patient": self.baby["id"], "vaccine": self.bcg["id"]}, "Rehema")
        with self.assertRaises(Forbidden):
            self.do("vaccine.set", {"code": "OPV", "name": "Polio", "weeks": [6]})
        other, there = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("immunisations.card.show", {"patient": self.baby["id"]}, other, there)
        with self.assertRaises(NotFound):
            self.call("immunisations.dose.give", {"patient": self.baby["id"], "vaccine": self.bcg["id"]}, other,
                      there)
