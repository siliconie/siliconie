from datetime import date, timedelta

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification
from siliconie.patients.interface import api

from support import PatientsTestCase


class Layers(LayerTests):
    package = "siliconie.patients"


class Attacks(AttackTests):
    packages = ["patients"]


class Records(PatientsTestCase):
    def setUp(self):
        super().setUp()
        self.doctor, self.clinic = self.owner("Daktari")
        self.desk = self.person("Rehema")
        self.join(self.desk, self.clinic)
        self.grant(self.desk, "receptionist", self.clinic)
        self.nurse = self.person("Neema")
        self.join(self.nurse, self.clinic)
        self.grant(self.nurse, "clinician", self.clinic)

    def manage(self, op, data=None, by=None):
        return self.call(f"patients.{op}", data, by or self.doctor, self.clinic)

    def register(self, **extra):
        return self.manage("patient.register", {"name": "Amina Juma", "sex": "female", "date_of_birth": "1990-04-02",
                                                "phone": "+255 712 345 678", **extra}, self.desk)

    def test_reception_registers_and_finds_patients_but_never_sees_the_record(self):
        p = self.register(next_of_kin=[{"name": "Juma", "relation": "father", "phone": "0713000000"}])
        self.assertEqual((p["number"], p["phone"]), ("P-000001", "+255712345678"))
        self.assertNotIn("allergies", p)
        second = self.register(name="Baraka", number="OPD/2026/7")
        self.assertEqual(second["number"], "OPD/2026/7")
        with self.assertRaises(Conflict) as taken:
            self.register(name="Other", number="opd/2026/7")
        self.assertEqual(taken.exception.code, "patient_number_taken")
        found = self.manage("patient.find", {"q": "amina"}, self.desk)["items"]
        self.assertEqual([x["number"] for x in found], ["P-000001"])
        self.assertEqual(len(self.manage("patient.find", {"q": "712345678"}, self.desk)["items"]), 2)  # same phone
        with self.assertRaises(Forbidden):
            self.manage("record.open", {"id": p["id"]}, self.desk)

    def test_clinicians_keep_the_record_and_every_look_is_logged(self):
        p = self.register()
        rec = self.manage("record.set", {"id": p["id"], "blood_group": "o+",
                                         "allergies": [{"substance": "Penicillin", "reaction": "Rash",
                                                        "severity": "severe"}],
                                         "conditions": [{"name": "Asthma", "code": "j45", "since": "2010-01-01"}]},
                          self.nurse)
        self.assertEqual((rec["blood_group"], rec["conditions"][0]["code"]), ("O+", "J45"))
        self.manage("record.open", {"id": p["id"]}, self.nurse)
        log = self.manage("record.accesses", {"id": p["id"]})["items"]
        self.assertEqual([a["what"] for a in log], ["viewed", "changed", "registered"])
        self.assertEqual(log[1]["note"], "blood group, allergies, conditions")
        self.assertEqual(log[0]["by"], str(self.nurse.id))
        with self.assertRaises(Forbidden):
            self.manage("record.accesses", {"id": p["id"]}, self.nurse)
        self.assertEqual(api.allergies(self.clinic_id(), p["id"])[0]["substance"], "Penicillin")

    def test_what_is_given_is_checked(self):
        p = self.register()
        tomorrow = (date.today() + timedelta(days=2)).isoformat()
        for given, field, code in [
            ({"name": "X", "date_of_birth": tomorrow}, "date_of_birth", "invalid_date_of_birth"),
            ({"name": "X", "sex": "boy"}, "sex", "invalid_patient_sex"),
            ({"name": "X", "phone": "12ab"}, "phone", "invalid_phone"),
            ({"name": "X", "number": "a b"}, "number", "invalid_patient_number"),
        ]:
            with self.assertRaises(Invalid) as bad:
                self.manage("patient.register", given, self.desk)
            self.assertEqual(bad.exception.fields, {field: code})
        for given, field, code in [
            ({"blood_group": "C+"}, "blood_group", "invalid_blood_group"),
            ({"conditions": [{"name": "Diabetes", "code": "diabetes"}]}, "conditions", "invalid_icd10"),
            ({"allergies": [{"substance": "Dust", "severity": "awful"}]}, "allergies", "invalid_allergy"),
            ({}, "allergies", "nothing_to_change"),
        ]:
            with self.assertRaises(Invalid) as bad:
                self.manage("record.set", {"id": p["id"], **given}, self.nurse)
            self.assertEqual(bad.exception.fields, {field: code})

    def test_a_linked_patient_sees_their_record_and_who_looked(self):
        amina = self.person("Amina")
        p = self.register()
        self.manage("record.set", {"id": p["id"], "notes": "Follow up in March"}, self.nurse)
        self.manage("patient.link", {"id": p["id"], "person": str(amina.id)}, self.desk)
        self.assertTrue(Notification.objects.filter(recipient_id=amina.id,
                                                    title="Your health record is linked").exists())
        other = self.register(name="Someone else")
        with self.assertRaises(Conflict) as twice:
            self.manage("patient.link", {"id": other["id"], "person": str(amina.id)}, self.desk)
        self.assertEqual(twice.exception.code, "person_already_a_patient")
        mine = self.call("patients.mine.list", None, amina, self.clinic, audience="member")["items"]
        self.assertEqual((len(mine), mine[0]["notes"]), (1, "Follow up in March"))
        log = self.call("patients.mine.accesses", {"id": p["id"]}, amina, self.clinic, audience="member")["items"]
        self.assertEqual(log[0]["what"], "linked")
        stranger = self.person("Stranger")
        with self.assertRaises(NotFound):
            self.call("patients.mine.accesses", {"id": p["id"]}, stranger, self.clinic, audience="member")

    def test_archived_records_hide_from_search_and_take_no_changes(self):
        p = self.register()
        self.manage("patient.archive", {"id": p["id"]})
        self.assertEqual(self.manage("patient.find", {"q": "Amina"}, self.desk)["items"], [])
        self.assertEqual(len(self.manage("patient.find", {"q": "Amina", "archived": True}, self.desk)["items"]), 1)
        with self.assertRaises(Conflict) as archived:
            self.manage("record.set", {"id": p["id"], "notes": "x"}, self.nurse)
        self.assertEqual(archived.exception.code, "patient_archived")
        self.manage("patient.archive", {"id": p["id"], "undo": True})
        self.manage("record.set", {"id": p["id"], "notes": "back"}, self.nurse)

    def test_another_place_cannot_reach_the_record(self):
        p = self.register()
        other_doctor, other_clinic = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("patients.record.open", {"id": p["id"]}, other_doctor, other_clinic)
        self.assertIsNone(api.patient(self.id_of(other_clinic), p["id"]))

    def test_personal_data_exports_the_record_and_erasing_keeps_it(self):
        amina = self.person("Amina")
        p = self.register()
        self.manage("patient.link", {"id": p["id"], "person": str(amina.id)}, self.desk)
        from siliconie.kernel.isolation import system_context
        from siliconie.patients.application import personal
        with system_context(self.clinic_id()) as ctx:
            out = personal.export(ctx, amina.id)
            self.assertEqual((len(out), out[0]["name"]), (1, "Amina Juma"))
            self.assertEqual(personal.erase(ctx, amina.id), 1)
        self.assertFalse(self.manage("patient.find", {"q": "Amina"}, self.desk)["items"][0]["linked"])

    def clinic_id(self):
        return self.id_of(self.clinic)
