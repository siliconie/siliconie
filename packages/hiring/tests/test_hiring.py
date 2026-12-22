import json
from datetime import datetime, timedelta, timezone

from django.core.serializers.json import DjangoJSONEncoder
from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Credentials, Forbidden, Invalid, NotFound, Request, Unauthenticated, execute
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.employment.interface import api as employment
from siliconie.hiring.application import personal
from siliconie.hiring.domain import rules
from siliconie.hiring.domain.errors import Rejected

from support import HiringTestCase


def utc_today():
    """Today as the packages count it: in UTC, not the machine's time zone."""
    return datetime.now(timezone.utc).date()

TODAY = utc_today()
LATER = datetime.now(timezone.utc) + timedelta(days=3)


class Layers(LayerTests):
    package = "siliconie.hiring"


class Attacks(AttackTests):
    packages = ["hiring"]


class Rules(SimpleTestCase):
    def test_values(self):
        self.assertEqual(rules.phone("0712 345-678"), "0712345678")
        self.assertEqual(rules.stages(["applied", "test", "offer"]), ["applied", "test", "offer"])
        for bad in ([], ["a", "a"], ["Hired"], ["hired"]):
            with self.assertRaises(Rejected):
                rules.stages(bad)
        with self.assertRaises(Rejected):
            rules.email("not-mail")


class Base(HiringTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        self.asha, self.juma = self.person("Asha"), self.person("Juma")
        self.join(self.asha, self.shop)
        job = self.call("positions.job.create", {"title": "Teller"}, self.boss, self.shop)
        self.seat = self.call("positions.position.create", {"job": job["id"], "headcount": 2}, self.boss, self.shop)

    def act(self, operation, data, by=None):
        return self.call(f"hiring.{operation}", data, by or self.boss, self.shop)

    def anon(self, operation, data, by=None):
        with self.captureOnCommitCallbacks(execute=True):
            values = {"authorization": f"Bearer token-{by.id}"} if by else {}
            out = execute(Request(operation=f"hiring.{operation}", input=data, container=self.root.id,
                                  audience="member", credentials=Credentials(values, "203.0.113.9")))
        self.settle()
        return json.loads(json.dumps(out.data, cls=DjangoJSONEncoder))

    def opening(self, **more):
        o = self.act("opening.create", {"title": "Teller", "position": self.seat["id"], "pay_min": "500000",
                                        "pay_max": "800000", "currency": "TZS", "hiring_manager": str(self.asha.id),
                                        "questions": ["Why us?"], **more})
        return self.act("opening.status", {"id": o["id"], "status": "open"})


class Openings(Base):
    def test_an_opening(self):
        o = self.act("opening.create", {"title": "Clerk"})
        self.assertEqual((o["status"], o["stages"]), ("draft", ["applied", "screening", "interview", "offer"]))
        with self.assertRaises(Invalid):
            self.act("opening.update", {"id": o["id"], "pay_min": "9", "pay_max": "1", "currency": "TZS"})
        with self.assertRaises(Invalid):
            self.act("opening.update", {"id": o["id"], "pay_min": "9"})  # no currency
        with self.assertRaises(Invalid):
            self.act("opening.update", {"id": o["id"], "criteria": [{"key": "a", "title": "A", "weight": 40}]})
        with self.assertRaises(Conflict):
            self.act("opening.status", {"id": o["id"], "status": "on_hold"})
        self.act("opening.status", {"id": o["id"], "status": "open"})
        self.assertEqual(self.anon("jobs.list", {"place": str(self.id_of(self.shop))})["items"][0]["title"], "Clerk")
        self.act("opening.status", {"id": o["id"], "status": "closed"})
        self.assertEqual(self.anon("jobs.list", {"place": str(self.id_of(self.shop))})["items"], [])
        with self.assertRaises(Conflict):
            self.act("opening.update", {"id": o["id"], "title": "x"})
        with self.assertRaises(Forbidden):
            self.call("hiring.opening.create", {"title": "x"}, self.juma, self.shop)


class Pipeline(Base):
    def test_from_jobs_page_to_hired(self):
        o = self.opening(criteria=[{"key": "skill", "title": "Skill", "weight": 100, "max": 10}])
        job = self.anon("jobs.show", {"id": o["id"]})
        self.assertNotIn("criteria", job)
        stranger = self.anon("jobs.apply", {"opening": o["id"], "name": "Neema", "email": "neema@example.com",
                                            "answers": ["Close to home"]})
        self.assertEqual(stranger["stage"], "applied")
        with self.assertRaises(Conflict):
            self.anon("jobs.apply", {"opening": o["id"], "name": "Other", "email": "NEEMA@example.com"})
        self.assertEqual(self.act("candidate.list", {"text": "neema"})["items"][0]["name"], "Neema")  # unchanged
        mine = self.anon("jobs.apply", {"opening": o["id"], "phone": "0712345678"}, by=self.juma)
        self.assertTrue(Notification.objects.filter(type="hiring.update", recipient_id=self.asha.id).exists())

        board = self.act("application.list", {"opening": o["id"]})
        self.assertEqual(sorted(a["name"] for a in board["items"]), ["Juma", "Neema"])
        with self.assertRaises(Invalid):
            self.act("application.move", {"id": mine["id"], "stage": "nowhere"})
        self.act("application.move", {"id": mine["id"], "stage": "interview", "note": "Good answers"})

        i = self.act("interview.schedule", {"application": mine["id"], "starts_at": LATER.isoformat(),
                                            "interviewers": [str(self.boss.id), str(self.asha.id)]})
        self.assertIsNotNone(i["scorecard"])
        self.call("hiring.interviews.feedback", {"id": i["id"], "verdict": "yes", "note": "Calm"}, self.asha,
                  self.shop, audience="member")
        held = self.call("hiring.interviews.mine", {}, self.boss, self.shop, audience="member")["items"][0]
        self.assertEqual((held["name"], held["feedback"]), ("Juma", []))  # Asha's verdict stays hidden till held
        with self.assertRaises(NotFound):
            self.call("hiring.interviews.feedback", {"id": i["id"], "verdict": "yes"}, self.juma, self.shop,
                      audience="member")
        sheet = self.call("scoring.mine.show", {"id": i["scorecard"]}, self.boss, self.shop)
        entry = sheet["entries"][0]["id"]
        self.call("scoring.mine.save", {"id": i["scorecard"], "marks": {entry: {"skill": {"points": 8}}}}, self.boss,
                  self.shop)
        self.call("scoring.mine.submit", {"id": i["scorecard"]}, self.boss, self.shop)
        self.grant(self.asha, "manager", self.shop)  # scoring's manager may score
        self.call("scoring.mine.save", {"id": i["scorecard"], "marks": {entry: {"skill": {"points": 6}}}}, self.asha,
                  self.shop)
        self.call("scoring.mine.submit", {"id": i["scorecard"]}, self.asha, self.shop)
        done = self.act("interview.complete", {"id": i["id"]})
        self.assertEqual((done["status"], done["score"], len(done["feedback"])), ("done", "70.00", 1))

        with self.assertRaises(Conflict):
            self.act("application.hire", {"id": mine["id"]})
        offer = self.act("offer.create", {"application": mine["id"], "pay": "700000", "start_on": str(TODAY),
                                          "expires_on": str(TODAY + timedelta(days=7))})
        self.assertEqual((offer["currency"], offer["status"]), ("TZS", "draft"))
        self.assertEqual(self.anon("mine.applications", {}, by=self.juma)["items"][0]["offers"], [])  # drafts hidden
        self.act("offer.send", {"id": offer["id"]})
        with self.assertRaises(NotFound):
            self.anon("mine.answer", {"id": offer["id"], "accept": True}, by=self.asha)
        self.anon("mine.answer", {"id": offer["id"], "accept": True, "note": "Thank you"}, by=self.juma)
        hired = self.act("application.hire", {"id": mine["id"]})
        self.assertEqual((hired["status"], hired["employed"]), ("hired", True))
        self.assertTrue(employment.employed(self.id_of(self.shop), self.juma.id))
        self.act("application.reject", {"id": stranger["id"], "reason": "Hired someone else"})
        self.assertEqual(self.act("opening.show", {"id": o["id"]})["hired"], 1)
        with self.assertRaises(Unauthenticated):
            self.anon("mine.applications", {})

    def test_staff_add_and_offers(self):
        o = self.opening(headcount=1)
        c = self.act("candidate.create", {"name": "Baraka", "phone": "+255700000001", "source": "agency"})
        with self.assertRaises(Invalid):
            self.act("candidate.create", {"name": "Nobody"})
        a = self.act("application.add", {"opening": o["id"], "candidate": c["id"]})
        x = self.act("offer.create", {"application": a["id"], "pay": "600000", "start_on": str(TODAY),
                                      "expires_on": str(TODAY + timedelta(days=3))})
        with self.assertRaises(Conflict):
            self.act("offer.create", {"application": a["id"], "pay": "1", "start_on": str(TODAY),
                                      "expires_on": str(TODAY)})
        with self.assertRaises(Forbidden):
            self.call("hiring.offer.send", {"id": x["id"]}, self.asha, self.shop)
        self.act("offer.send", {"id": x["id"]})
        with self.assertRaises(Conflict):
            self.act("offer.update", {"id": x["id"], "pay": "1"})
        self.act("offer.answer", {"id": x["id"], "accept": True, "note": "By phone"})
        hired = self.act("application.hire", {"id": a["id"]})
        self.assertFalse(hired["employed"])  # no account to take on
        self.assertEqual(self.act("opening.show", {"id": o["id"]})["status"], "filled")
        with self.assertRaises(NotFound):
            self.anon("jobs.apply", {"opening": o["id"], "name": "Late", "email": "late@example.com"})

    def test_withdraw_and_personal_data(self):
        o = self.opening()
        a = self.anon("jobs.apply", {"opening": o["id"], "cover_note": "Hello", "answers": ["Pay"]}, by=self.juma)
        self.anon("mine.withdraw", {"id": a["id"], "reason": "Took another job"}, by=self.juma)
        with self.assertRaises(Conflict):
            self.act("application.move", {"id": a["id"], "stage": "screening"})
        with system_context(self.root.id) as ctx:
            self.assertEqual(personal.export(ctx, self.juma.id)["applications"][0]["cover_note"], "Hello")
            personal.erase(ctx, self.juma.id)
            self.assertEqual(personal.export(ctx, self.juma.id)["applications"], [])
        shown = self.act("application.show", {"id": a["id"]})
        self.assertEqual((shown["name"], shown["cover_note"], shown["status"]), ("Erased", "", "withdrawn"))
