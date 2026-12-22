from datetime import datetime, timedelta, timezone
from decimal import Decimal

from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import Job
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.appraisals.application import personal
from siliconie.appraisals.domain import rules
from siliconie.appraisals.domain.entities import Cycle
from siliconie.appraisals.domain.errors import Rejected
from siliconie.appraisals.interface import api as appraisals

from support import AppraisalsTestCase


def utc_today():
    """Today as the packages count it: in UTC, not the machine's time zone."""
    return datetime.now(timezone.utc).date()

TODAY = utc_today()


class Layers(LayerTests):
    package = "siliconie.appraisals"


class Attacks(AttackTests):
    packages = ["appraisals"]


class Rules(SimpleTestCase):
    def test_answers(self):
        c = Cycle(id=None, container_id=None, name="H1", start_on=TODAY, end_on=TODAY, due_on=TODAY)
        self.assertEqual(rules.answers(c, {"overall": 4, "strengths": " Fast "}, complete=True),
                         {"overall": 4, "strengths": "Fast"})
        self.assertEqual(rules.rating(c, {"overall": 4}), Decimal("4.00"))
        for wrong in ({"overall": 6}, {"overall": True}, {"nope": 1}):
            with self.assertRaises(Rejected):
                rules.answers(c, wrong, complete=False)
        with self.assertRaises(Rejected):
            rules.answers(c, {"strengths": "x"}, complete=True)
        with self.assertRaises(Rejected):
            rules.questions([{"key": "a", "text": "A", "kind": "rating"}, {"key": "a", "text": "B", "kind": "text"}])


class Base(AppraisalsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        self.asha, self.juma, self.neema = self.person("Asha"), self.person("Juma"), self.person("Neema")
        lead = self.call("positions.job.create", {"title": "Head"}, self.boss, self.shop)
        job = self.call("positions.job.create", {"title": "Clerk"}, self.boss, self.shop)
        head = self.call("positions.position.create", {"job": lead["id"]}, self.boss, self.shop)
        desk = self.call("positions.position.create", {"job": job["id"], "reports_to": head["id"], "headcount": 2},
                         self.boss, self.shop)
        for who, where in ((self.asha, head), (self.juma, desk), (self.neema, desk)):
            self.call("employment.hire", {"person": str(who.id), "position": where["id"]}, self.boss, self.shop)

    def act(self, operation, data, by=None):
        return self.call(f"appraisals.{operation}", data, by or self.boss, self.shop)

    def me(self, operation, data, who):
        return self.call(f"appraisals.{operation}", data, who, self.shop, audience="member")

    def cycle(self, **more):
        c = self.act("cycle.create", {"name": "2026 year end", "start_on": str(TODAY - timedelta(days=180)),
                                      "end_on": str(TODAY), "due_on": str(TODAY + timedelta(days=14)), **more})
        return self.act("cycle.open", {"id": str(c["id"])})

    def mine(self, who, kind):
        return next(r for r in self.me("mine.to_write", {}, who)["items"] if r["kind"] == kind)


class Cycles(Base):
    def test_a_year_end_review(self):
        self.call("goals.goal.create", {"person": str(self.juma.id), "title": "Open 30 accounts",
                                        "due_on": str(TODAY - timedelta(days=10))}, self.boss, self.shop)
        c = self.cycle(kinds=["self", "manager", "peer"])
        self.assertEqual((c["status"], c["reviewed"], c["reviews"], c["without_reviewer"]), ("open", 3, 6, 1))
        self.assertTrue(Job.objects.filter(key__startswith="appraisals:remind:").exists())
        mine = self.mine(self.juma, "self")
        self.assertEqual(self.me("review.open", {"id": str(mine["id"])}, self.juma)["goals"][0]["title"],
                         "Open 30 accounts")
        self.me("review.save", {"id": str(mine["id"]), "answers": {"strengths": "New accounts"}}, self.juma)
        with self.assertRaises(Invalid):
            self.me("review.save", {"id": str(mine["id"]), "answers": {}, "send": True}, self.juma)
        self.me("review.save", {"id": str(mine["id"]), "answers": {"overall": 4}, "send": True}, self.juma)
        self.assertTrue(Notification.objects.filter(type="appraisals.review", recipient_id=self.asha.id).exists())

        boss_review = self.mine(self.asha, "manager")
        self.assertEqual(boss_review["name"], "Juma")
        with self.assertRaises(NotFound):  # not sent yet: Juma cannot see it
            self.me("review.open", {"id": str(boss_review["id"])}, self.juma)
        peers = self.me("mine.peers", {"cycle": str(c["id"]), "peers": [str(self.neema.id)]}, self.juma)["items"]
        self.me("review.save", {"id": str(peers[0]["id"]), "answers": {"overall": 5}, "send": True}, self.neema)
        with self.assertRaises(NotFound):  # Juma does not see what a peer wrote
            self.me("review.open", {"id": str(peers[0]["id"])}, self.juma)
        self.assertEqual(self.me("review.open", {"id": str(peers[0]["id"])}, self.asha)["rating"], "5.00")
        self.me("review.save", {"id": str(boss_review["id"]), "answers": {"overall": 3, "improve": "Follow up"},
                                "send": True}, self.asha)
        shown = self.me("review.acknowledge", {"id": str(boss_review["id"]), "response": "Agreed"}, self.juma)
        self.assertEqual((shown["rating"], shown["response"]), ("3.00", "Agreed"))
        with self.assertRaises(Conflict):
            self.me("review.acknowledge", {"id": str(boss_review["id"])}, self.juma)
        self.assertEqual([str(r["rating"]) for r in appraisals.ratings(self.id_of(self.shop), self.juma.id)],
                         ["3.00"])
        team = self.me("team.reviews", {"cycle": str(c["id"])}, self.asha)["items"]
        self.assertEqual(len(team), 5)  # Juma's and Neema's self and manager reviews, and Neema's peer one of Juma

    def test_hr_fill_the_gaps(self):
        c = self.cycle(people=[str(self.asha.id)], kinds=["manager"])
        r = self.act("review.list", {"cycle": str(c["id"])})["items"][0]
        self.assertIsNone(r["reviewer"])  # Asha has no manager
        self.act("review.write", {"id": str(r["id"]), "answers": {"overall": 5}, "send": True})
        with self.assertRaises(Conflict):
            self.act("cycle.update", {"id": str(c["id"]), "name": "New"})
        other = self.cycle(people=[str(self.asha.id)], kinds=["manager"])
        r2 = self.act("review.list", {"cycle": str(other["id"])})["items"][0]
        with self.assertRaises(Invalid):
            self.act("review.assign", {"id": str(r2["id"]), "reviewer": str(self.asha.id)})
        self.act("review.assign", {"id": str(r2["id"]), "reviewer": str(self.juma.id)})
        with self.assertRaises(Conflict):
            self.act("review.write", {"id": str(r2["id"]), "answers": {"overall": 2}})
        self.act("cycle.close", {"id": str(other["id"])})
        with self.assertRaises(Conflict):
            self.me("review.save", {"id": str(r2["id"]), "answers": {"overall": 2}}, self.juma)
        with self.assertRaises(Forbidden):
            self.call("appraisals.cycle.create", {}, self.juma, self.shop)


class Notes(Base):
    def test_feedback(self):
        self.me("feedback.give", {"to": str(self.juma.id), "kind": "praise", "text": "Great stock count",
                                  "to_manager": True}, self.neema)
        self.me("feedback.give", {"to": str(self.juma.id), "kind": "suggestion", "text": "Just for you"}, self.neema)
        with self.assertRaises(Invalid):
            self.me("feedback.give", {"to": str(self.juma.id), "kind": "praise", "text": "Me"}, self.juma)
        self.assertEqual(len(self.me("feedback.mine", {}, self.juma)["items"]), 2)
        self.assertEqual([f["text"] for f in self.me("feedback.mine", {"team": True}, self.asha)["items"]],
                         ["Great stock count"])
        self.assertTrue(Notification.objects.filter(type="appraisals.review", recipient_id=self.juma.id).exists())

    def test_an_improvement_plan(self):
        start = {"person": str(self.juma.id), "reason": "Late too often", "start_on": str(TODAY),
                 "end_on": str(TODAY + timedelta(days=60)), "items": ["On time every day", "Weekly check-in"]}
        with self.assertRaises(Invalid):
            self.me("plans.start", {**start, "person": str(self.boss.id)}, self.asha)
        p = self.me("plans.start", start, self.asha)
        self.assertEqual((p["manager_name"], [i["done"] for i in p["items"]]), ("Asha", [False, False]))
        with self.assertRaises(Conflict):
            self.act("plan.start", start)
        with self.assertRaises(NotFound):
            self.me("plans.update", {"id": str(p["id"]), "items": []}, self.neema)
        self.me("plans.acknowledge", {"id": str(p["id"])}, self.juma)
        self.me("plans.update", {"id": str(p["id"]), "items": [{"text": "On time every day", "done": True},
                                                               "Weekly check-in"]}, self.asha)
        done = self.me("plans.close", {"id": str(p["id"]), "status": "passed", "outcome": "On time for 8 weeks"},
                       self.asha)
        self.assertEqual(done["status"], "passed")
        self.assertEqual(len(self.me("plans.mine", {}, self.juma)["items"]), 1)

    def test_a_person_s_data(self):
        self.me("feedback.give", {"to": str(self.juma.id), "kind": "praise", "text": "Thanks"}, self.neema)
        with system_context(self.root.id) as ctx:
            self.assertEqual(personal.export(ctx, self.neema.id)["feedback"][0]["text"], "Thanks")
            personal.erase(ctx, self.neema.id)
            self.assertEqual(personal.export(ctx, self.juma.id)["feedback"][0]["text"], "")
