from datetime import datetime, timedelta, timezone
from uuid import UUID

from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import Job
from siliconie.notifications.models import Notification

from siliconie.credentials.models import Record
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.skills.application.catalogue import levels_of
from siliconie.training.application import personal
from siliconie.training.domain import rules
from siliconie.training.domain.errors import Rejected
from siliconie.training.interface import api as training

from support import TrainingTestCase

SOON = datetime.now(timezone.utc) + timedelta(days=5)


def utc_today():
    return datetime.now(timezone.utc).date()


class Layers(LayerTests):
    package = "siliconie.training"


class Attacks(AttackTests):
    packages = ["training"]


class Rules(SimpleTestCase):
    def test_values(self):
        self.assertEqual(rules.skills([{"skill": "a", "level": 2}]), [{"skill": "a", "level": 2}])
        for bad in ([{"skill": "a", "level": 5}], [{"level": 1}], "x"):
            with self.assertRaises(Rejected):
                rules.skills(bad)
        with self.assertRaises(Rejected):
            rules.certificate({"title": "x", "valid_months": 0})


class Base(TrainingTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        self.asha, self.juma, self.neema = self.person("Asha"), self.person("Juma"), self.person("Neema")
        lead = self.call("positions.job.create", {"title": "Head"}, self.boss, self.shop)
        job = self.call("positions.job.create", {"title": "Teller"}, self.boss, self.shop)
        head = self.call("positions.position.create", {"job": lead["id"]}, self.boss, self.shop)
        desk = self.call("positions.position.create", {"job": job["id"], "reports_to": head["id"], "headcount": 2},
                         self.boss, self.shop)
        for who, where in ((self.asha, head), (self.juma, desk), (self.neema, desk)):
            self.call("employment.hire", {"person": str(who.id), "position": where["id"]}, self.boss, self.shop)
        self.skill = self.call("skills.skill.create", {"name": "Cash handling"}, self.boss, self.shop)

    def act(self, operation, data, by=None):
        return self.call(f"training.{operation}", data, by or self.boss, self.shop)

    def me(self, operation, data, who):
        return self.call(f"training.{operation}", data, who, self.shop, audience="member")

    def course(self, **more):
        return self.act("course.create", {"title": "Cash handling", "provider": "Head office", "pass_mark": "60",
                                          "skills": [{"skill": self.skill["id"], "level": 2}],
                                          "certificate": {"title": "Cash handler", "valid_months": 12}, **more})


class Courses(Base):
    def test_a_course_and_its_sessions(self):
        with self.assertRaises(Invalid):
            self.act("course.create", {"title": "X", "skills": [{"skill": str(UUID(int=1)), "level": 1}]})
        with self.assertRaises(Invalid):
            self.act("course.create", {"title": "X", "cost": "100"})  # no currency
        c = self.course()
        s = self.act("session.create", {"course": c["id"], "starts_at": SOON.isoformat(),
                                        "ends_at": (SOON + timedelta(hours=6)).isoformat(), "seats": 1})
        with self.assertRaises(Conflict):
            self.act("enrolment.add", {"course": c["id"], "session": s["id"],
                                       "people": [str(self.juma.id), str(self.neema.id)]})
        got = self.act("enrolment.add", {"course": c["id"], "session": s["id"], "people": [str(self.juma.id)],
                                         "due_on": str(utc_today() + timedelta(days=30))})["items"]
        self.assertTrue(Notification.objects.filter(type="training.update", recipient_id=self.juma.id).exists())
        self.assertTrue(Job.objects.filter(key__startswith="training:due:").exists())
        again = self.act("enrolment.add", {"course": c["id"], "people": [str(self.juma.id)]})["items"]
        self.assertEqual(again[0]["id"], got[0]["id"])
        self.act("session.end", {"id": s["id"], "status": "cancelled", "note": "Trainer ill"})
        self.assertIsNone(self.act("enrolment.list", {"course": c["id"]})["items"][0]["session"])
        self.act("course.retire", {"id": c["id"]})
        with self.assertRaises(Conflict):
            self.act("enrolment.add", {"course": c["id"], "people": [str(self.neema.id)]})
        with self.assertRaises(Forbidden):
            self.call("training.course.create", {"title": "x"}, self.juma, self.shop)

    def test_pass_and_fail(self):
        c = self.course()
        both = self.act("enrolment.add", {"course": c["id"], "people": [str(self.juma.id), str(self.neema.id)]})
        juma, neema = (x["id"] for x in sorted(both["items"], key=lambda x: x["name"]))
        with self.assertRaises(Invalid):
            self.act("enrolment.finish", {"id": juma})  # a pass mark needs a score
        done = self.act("enrolment.finish", {"id": juma, "score": "72"})
        self.assertEqual(done["status"], "completed")
        record = Record.objects.get(id=done["certificate"])
        self.assertEqual((record.person_id, record.title, record.expires_on.year),
                         (self.juma.id, "Cash handler", utc_today().year + 1))
        self.assertEqual(levels_of(self.id_of(self.shop), self.juma.id)[UUID(self.skill["id"])], 2)
        failed = self.act("enrolment.finish", {"id": neema, "score": "40"})
        self.assertEqual((failed["status"], failed["certificate"]), ("failed", None))
        with self.assertRaises(Conflict):
            self.act("enrolment.finish", {"id": juma, "score": "90"})
        self.me("mine.rate", {"id": juma, "rating": 4, "comment": "Useful"}, self.juma)
        with self.assertRaises(NotFound):
            self.me("mine.rate", {"id": juma, "rating": 4}, self.neema)
        self.assertEqual(self.act("course.show", {"id": c["id"]})["rating"], "4.00")
        self.assertEqual([x["title"] for x in training.completed(self.id_of(self.shop), self.juma.id)],
                         ["Cash handling"])


class Requests(Base):
    def test_ask_and_the_manager_decides(self):
        c = self.course()
        shown = self.me("catalogue", {}, self.juma)["items"]
        self.assertEqual(shown[0]["title"], "Cash handling")
        x = self.me("mine.request", {"course": c["id"], "reason": "For the new till"}, self.juma)
        self.assertEqual(x["status"], "requested")
        with self.assertRaises(Conflict):
            self.me("mine.request", {"course": c["id"]}, self.juma)
        self.assertTrue(Notification.objects.filter(type="training.update", recipient_id=self.asha.id).exists())
        with self.assertRaises(NotFound):
            self.me("team.decide", {"id": x["id"], "approve": True}, self.neema)
        with self.assertRaises(Invalid):
            self.me("team.decide", {"id": x["id"], "approve": False}, self.asha)
        self.assertEqual(len(self.me("team.list", {}, self.asha)["items"]), 1)
        ok = self.me("team.decide", {"id": x["id"], "approve": True}, self.asha)
        self.assertEqual(ok["status"], "enrolled")
        self.me("mine.withdraw", {"id": x["id"], "reason": "Moved branch"}, self.juma)
        closed = self.course(title="Vault", open_to_requests=False)
        with self.assertRaises(Conflict):
            self.me("mine.request", {"course": closed["id"]}, self.juma)

    def test_a_person_s_data(self):
        c = self.course()
        x = self.me("mine.request", {"course": c["id"], "reason": "Curious"}, self.juma)
        with system_context(self.root.id) as ctx:
            self.assertEqual(personal.export(ctx, self.juma.id)["enrolments"][0]["reason"], "Curious")
            personal.erase(ctx, self.juma.id)
        self.assertEqual(self.act("enrolment.list", {"person": str(self.juma.id)})["items"][0]["reason"], "")
        self.assertEqual(x["status"], "requested")
