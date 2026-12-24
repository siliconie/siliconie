from datetime import date, timedelta

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.admissions.application import applying, personal
from siliconie.admissions.application.ports import store
from siliconie.admissions.interface import api as admissions

from support import AdmissionsTestCase


class Layers(LayerTests):
    package = "siliconie.admissions"


class Attacks(AttackTests):
    packages = ["admissions"]


class Base(AdmissionsTestCase):
    def setUp(self):
        super().setUp()
        self.head, self.school = self.owner("Head")
        self.mama, self.baba = self.person("Mama Asha"), self.person("Baba Juma")
        year = self.call("academics.period.create", {"name": "2027", "start_on": "2027-01-04",
                                                     "end_on": "2027-12-03"}, self.head, self.school)
        prog = self.call("academics.programme.create", {"code": "OL", "name": "O-Level", "stages": 4,
                                                        "stage_label": "Form"}, self.head, self.school)
        self.intake = self.act("intake.create", {"programme": prog["id"], "period": year["id"], "stage": 1,
                                                 "seats": 1})
        self.act("intake.open", {"id": self.intake["id"]})

    def act(self, operation, data, by=None):
        return self.call(f"admissions.{operation}", data, by or self.head, self.school)

    def me(self, operation, data, who):
        return self.call(f"admissions.{operation}", data, who, self.school, audience="member")

    def send(self, who, name, **more):
        return self.me("application.send", {"intake": self.intake["id"], "name": name, "guardian_name": who.id and
                                            "Guardian", "guardian_phone": "+255 712 345 678", **more}, who)


class Applying(Base):
    def test_an_applicant_is_offered_takes_up_the_place_and_is_admitted(self):
        self.assertEqual(self.intake["name"], "O-Level 2027")
        self.assertEqual(self.intake["stage_name"], "Form 1")
        opened = self.me("open", {}, self.mama)["items"]
        self.assertEqual([i["name"] for i in opened], ["O-Level 2027"])
        self.assertNotIn("counts", opened[0])
        with self.assertRaises(Invalid) as err:
            self.me("application.send", {"intake": self.intake["id"], "name": "Asha"}, self.mama)
        self.assertEqual(err.exception.fields, {"phone": "give_a_way_to_reach"})
        asha = self.send(self.mama, "Asha", date_of_birth="2014-05-02", sex="female",
                         previous_school="Mlimani Primary")
        self.assertEqual((asha["number"], asha["status"]), ("00001", "submitted"))
        with self.assertRaises(Conflict) as err:
            self.send(self.mama, "asha")
        self.assertEqual(err.exception.code, "already_applying")
        juma = self.send(self.baba, "Juma")

        found = self.act("application.list", {"q": "ash"})["items"]
        self.assertEqual([a["name"] for a in found], ["Asha"])
        self.act("application.review", {"id": asha["id"], "score": "82.5", "note": "Strong in maths"})
        self.assertNotIn("note", self.me("mine.show", {"id": asha["id"]}, self.mama))
        with self.assertRaises(NotFound):
            self.me("mine.show", {"id": asha["id"]}, self.baba)

        offered = self.act("application.offer", {"id": asha["id"], "expires_on": str(date.today() + timedelta(7))})
        self.assertEqual(offered["status"], "offered")
        with self.assertRaises(Conflict) as err:
            self.act("application.offer", {"id": juma["id"]})
        self.assertEqual(err.exception.code, "intake_full")
        self.act("application.waitlist", {"id": juma["id"]})
        with self.assertRaises(Conflict):
            self.me("mine.amend", {"id": asha["id"], "phone": "0712000000"}, self.mama)
        with self.assertRaises(Conflict) as err:
            self.act("application.admit", {"id": asha["id"]})
        self.assertEqual(err.exception.code, "cannot_admit_now")
        self.assertEqual(self.me("mine.answer", {"id": asha["id"], "accept": True}, self.mama)["status"], "accepted")
        admitted = self.act("application.admit", {"id": asha["id"]})
        self.assertEqual(admitted["status"], "admitted")
        told = list(Notification.objects.filter(recipient_id=self.mama.id).order_by("id").values_list(
            "title", flat=True))
        self.assertEqual(told, ["Asha is offered a place in O-Level 2027", "Asha is admitted to O-Level 2027"])
        self.assertEqual(admissions.application(asha["id"])["previous_school"], "Mlimani Primary")
        shown = self.act("intake.show", {"id": self.intake["id"]})
        self.assertEqual((shown["seats_left"], shown["counts"]["waitlisted"]), (0, 1))

    def test_rejections_carry_a_reason_and_offers_run_out(self):
        a = self.send(self.mama, "Asha")
        b = self.send(self.baba, "Juma")
        self.act("application.reject", {"id": b["id"], "reason": "Places went to younger pupils"})
        note = Notification.objects.get(recipient_id=self.baba.id)
        self.assertEqual((note.title, note.body), ("Juma was not offered a place in O-Level 2027",
                                                   "Places went to younger pupils"))
        self.assertEqual(self.me("mine.show", {"id": b["id"]}, self.baba)["reason"], "Places went to younger pupils")
        self.act("application.offer", {"id": a["id"], "expires_on": str(date.today())})
        x = store().applications.get(a["id"])
        x.offer_expires_on = date.today() - timedelta(days=1)
        store().applications.save(x)
        with self.assertRaises(Conflict) as err:
            self.me("mine.answer", {"id": a["id"], "accept": True}, self.mama)
        self.assertEqual(err.exception.code, "place_offer_expired")
        with system_context(self.id_of(self.school)) as ctx:
            self.assertEqual(applying.expire_due(ctx, x.id), "expired")
        self.assertEqual(self.me("mine.show", {"id": a["id"]}, self.mama)["status"], "expired")
        with self.assertRaises(Conflict):
            self.me("mine.withdraw", {"id": a["id"]}, self.mama)

    def test_closed_intakes_take_nothing_and_staff_see_only_their_own(self):
        a = self.send(self.mama, "Asha")
        self.me("mine.withdraw", {"id": a["id"]}, self.mama)
        self.act("intake.close", {"id": self.intake["id"]})
        with self.assertRaises(Conflict) as err:
            self.send(self.mama, "Asha")
        self.assertEqual(err.exception.code, "intake_not_taking")
        self.assertEqual(self.me("open", {}, self.mama)["items"], [])
        with self.assertRaises(Conflict):
            self.act("intake.remove", {"id": self.intake["id"]})
        other, there = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("admissions.application.show", {"id": a["id"]}, other, there)
        with self.assertRaises(Forbidden):
            self.call("admissions.application.list", {}, self.mama, self.school)

    def test_erasing_keeps_admissions_and_clears_the_rest(self):
        a = self.send(self.mama, "Asha", email="mama@example.com")
        with system_context(self.id_of(self.school)) as ctx:
            self.assertEqual(personal.export(ctx, self.mama.id)["applications"][0]["email"], "mama@example.com")
            self.assertEqual(personal.erase(ctx, self.mama.id), 1)
        self.assertEqual(admissions.application(a["id"])["name"], "(erased)")
