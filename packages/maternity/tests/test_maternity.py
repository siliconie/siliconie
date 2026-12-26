from datetime import timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests

from support import MaternityTestCase

DAR = ZoneInfo("Africa/Dar_es_Salaam")


class Layers(LayerTests):
    package = "siliconie.maternity"


class Attacks(AttackTests):
    packages = ["maternity"]


class Maternity(MaternityTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.clinic = self.owner("Daktari")
        self.staff = {}
        for name, role in (("Rehema", "receptionist"), ("Neema", "nurse")):
            p = self.person(name)
            self.join(p, self.clinic)
            self.grant(p, role, self.clinic)
            self.staff[name] = p
        self.amina = self.call("patients.patient.register", {"name": "Amina Juma", "sex": "female"}, self.boss,
                               self.clinic)
        self.today = timezone.localdate(timezone=DAR)
        self.lmp = self.today - timedelta(weeks=20)

    def do(self, op, data, who="Neema"):
        return self.call(f"maternity.{op}", data, self.staff[who], self.clinic)

    def open(self, **extra):
        return self.do("pregnancy.open", {"patient": self.amina["id"], "lmp": self.lmp, "gravida": 2, "para": 1,
                                          **extra})

    def test_a_pregnancy_is_followed_contact_by_contact_and_warning_signs_are_flagged(self):
        x = self.open()
        self.assertEqual((x["number"][:4], x["edd"], x["status"]),
                         ("ANC-", str(self.lmp + timedelta(days=280)), "ongoing"))
        c = self.do("contact.add", {"id": x["id"], "weight_kg": 68.5, "systolic": 150, "diastolic": 95,
                                    "fetal_heart_rate": 170, "presentation": "cephalic", "notes": "Headaches"})
        self.assertEqual((c["weeks"], c["flags"], c["next_due"]),
                         (20, ["high_blood_pressure", "fetal_heart_rate"], str(self.lmp + timedelta(weeks=26))))
        self.assertEqual(self.do("due.list", {"within": 7}, "Rehema")["items"], [])
        due = self.do("due.list", {"within": 60}, "Rehema")["items"]
        self.assertEqual([(d["patient_name"], d["flags"]) for d in due],
                         [("Amina Juma", ["high_blood_pressure", "fetal_heart_rate"])])
        shown = self.do("pregnancy.show", {"id": x["id"]})
        self.assertEqual([k["notes"] for k in shown["contacts"]], ["Headaches"])

    def test_a_delivery_records_each_baby_and_registers_those_born_alive(self):
        x = self.open()
        done = self.do("pregnancy.deliver", {"id": x["id"], "mode": "normal", "blood_loss_ml": 300, "babies": [
            {"sex": "female", "weight_g": 3100, "apgar_1": 8, "apgar_5": 9},
            {"sex": "male", "weight_g": 2100, "alive": False}]})
        babies = done["delivery"]["babies"]
        self.assertEqual((done["status"], babies[1]["patient"]), ("delivered", None))
        baby = self.call("patients.patient.find", {"q": "Baby of Amina"}, self.boss, self.clinic)["items"]
        self.assertEqual([(b["name"], b["sex"], b["date_of_birth"]) for b in baby],
                         [("Baby of Amina Juma (1)", "female", str(self.today))])
        self.assertEqual(babies[0]["patient"], baby[0]["id"])
        with self.assertRaises(Conflict) as over:
            self.do("contact.add", {"id": x["id"]})
        self.assertEqual(over.exception.code, "pregnancy_over")
        figures = self.do("figures.show", {}, "Rehema")
        self.assertEqual((figures["deliveries"], figures["babies"], figures["stillbirths"],
                          figures["low_birth_weight"], figures["caesarean_rate"]), (1, 2, 1, 1, 0.0))

    def test_pregnancies_follow_the_rules(self):
        juma = self.call("patients.patient.register", {"name": "Juma", "sex": "male"}, self.boss, self.clinic)
        with self.assertRaises(Conflict) as male:
            self.do("pregnancy.open", {"patient": juma["id"], "lmp": self.lmp})
        self.assertEqual(male.exception.code, "not_a_mother")
        with self.assertRaises(Invalid) as neither:
            self.do("pregnancy.open", {"patient": self.amina["id"]})
        self.assertEqual(neither.exception.fields, {"lmp": "give_lmp_or_edd"})
        with self.assertRaises(Invalid) as para:
            self.open(gravida=1, para=1)
        self.assertEqual(para.exception.fields, {"para": "para_beyond_gravida"})
        x = self.open()
        with self.assertRaises(Conflict) as twice:
            self.open()
        self.assertEqual(twice.exception.code, "pregnancy_open_already")
        with self.assertRaises(Invalid) as typo:
            self.do("contact.add", {"id": x["id"], "systolic": 1200})
        self.assertEqual(typo.exception.fields, {"systolic": "not_a_likely_value"})
        self.do("pregnancy.end", {"id": x["id"], "ending": "miscarriage", "note": "At 20 weeks"})
        self.assertEqual(self.do("figures.show", {}, "Rehema")["losses"], 1)
        self.assertEqual(self.open()["status"], "ongoing")

    def test_who_may_do_what_mothers_and_other_places(self):
        x = self.open()
        self.do("contact.add", {"id": x["id"], "notes": "Private"})
        with self.assertRaises(Forbidden):
            self.do("pregnancy.show", {"id": x["id"]}, "Rehema")
        person = self.person("Amina")
        self.call("patients.patient.link", {"id": self.amina["id"], "person": str(person.id)}, self.boss,
                  self.clinic)
        mine = self.call("maternity.mine.list", None, person, self.clinic, audience="member")["items"]
        self.assertEqual((mine[0]["edd"], mine[0]["contacts"]), (x["edd"], [str(self.today)]))
        self.assertNotIn("notes", str(mine[0]))
        other, there = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("maternity.pregnancy.show", {"id": x["id"]}, other, there)
