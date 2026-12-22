from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.leave.application import personal
from siliconie.leave.domain import rules
from siliconie.leave.domain.errors import Rejected
from siliconie.leave.interface import api as leave

from support import LeaveTestCase


def utc_today():
    """Today as the packages count it: in UTC, not the machine's time zone."""
    return datetime.now(timezone.utc).date()

YEAR = utc_today().year + 1


def monday(month: int, week: int = 0) -> date:
    first = date(YEAR, month, 1)
    return first + timedelta(days=(7 - first.weekday()) % 7 + 7 * week)


class Layers(LayerTests):
    package = "siliconie.leave"


class Attacks(AttackTests):
    packages = ["leave"]


class Rules(SimpleTestCase):
    def test_counting_days(self):
        mon = monday(3)
        week = [0, 1, 2, 3, 4]
        self.assertEqual(rules.count(mon, mon + timedelta(days=6), start_half=False, end_half=False, working=week,
                                     holidays=set()), 5)
        self.assertEqual(rules.count(mon, mon + timedelta(days=4), start_half=True, end_half=True, working=week,
                                     holidays={mon + timedelta(days=2)}), Decimal("3.0"))
        self.assertEqual(rules.count(mon + timedelta(days=5), mon + timedelta(days=6), start_half=False,
                                     end_half=False, working=week, holidays=set()), 0)
        for wrong in ("1.25", "-1", "abc", "400"):
            with self.assertRaises(Rejected):
                rules.days(wrong, "days")
        self.assertEqual(rules.days("-2.5", "x", below=True), Decimal("-2.5"))


class Base(LeaveTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        self.asha, self.juma = self.person("Asha"), self.person("Juma")
        lead = self.call("positions.job.create", {"title": "Head"}, self.boss, self.shop)
        job = self.call("positions.job.create", {"title": "Clerk"}, self.boss, self.shop)
        head = self.call("positions.position.create", {"job": lead["id"]}, self.boss, self.shop)
        desk = self.call("positions.position.create", {"job": job["id"], "reports_to": head["id"]}, self.boss,
                         self.shop)
        self.call("employment.hire", {"person": str(self.asha.id), "position": head["id"]}, self.boss, self.shop)
        self.call("employment.hire", {"person": str(self.juma.id), "position": desk["id"]}, self.boss, self.shop)
        self.annual = self.act("kind.create", {"name": "Annual", "days_a_year": "21", "carry_most": "5"})
        self.sick = self.act("kind.create", {"name": "Sick", "days_a_year": "0", "may_go_below": True,
                                             "paid": True})

    def act(self, operation, data, by=None):
        return self.call(f"leave.{operation}", data, by or self.boss, self.shop)

    def me(self, operation, data, who):
        return self.call(f"leave.{operation}", data, who, self.shop, audience="member")

    def ask(self, who, start, end=None, kind=None, **more):
        return self.me("mine.request", {"kind": (kind or self.annual)["id"], "start_on": str(start),
                                        "end_on": str(end or start), **more}, who)


class Asking(Base):
    def test_a_week_off_with_a_holiday(self):
        mon = monday(3)
        self.act("holiday.add", {"day": str(mon + timedelta(days=2)), "name": "Union Day"})
        seen = self.me("mine.preview", {"kind": self.annual["id"], "start_on": str(mon),
                                        "end_on": str(mon + timedelta(days=6))}, self.juma)
        self.assertEqual((seen["days"], seen["available"], seen["after"]), ("4.0", "21.0", "17.0"))
        r = self.ask(self.juma, mon, mon + timedelta(days=6), reason="Family visit")
        self.assertEqual((r["status"], r["via"], r["approver_name"], r["days"]), ("pending", "manager", "Asha", "4.0"))
        self.assertTrue(Notification.objects.filter(type="leave.requested", recipient_id=self.asha.id).exists())
        mine = {b["kind_name"]: b for b in self.me("mine.balances", {"year": YEAR}, self.juma)["items"]}
        self.assertEqual((mine["Annual"]["waiting"], mine["Annual"]["available"]), ("4.0", "17.0"))
        team = self.me("team.list", {}, self.asha)["items"]
        self.assertEqual([x["name"] for x in team], ["Juma"])
        done = self.me("team.decide", {"id": r["id"], "answer": "approve"}, self.asha)
        self.assertEqual((done["status"], done["decided_by_name"]), ("approved", "Asha"))
        self.assertTrue(Notification.objects.filter(type="leave.decided", recipient_id=self.juma.id).exists())
        self.assertEqual(leave.on_leave(self.id_of(self.shop), self.juma.id, mon)["kind"], "Annual")
        self.assertIsNone(leave.on_leave(self.id_of(self.shop), self.juma.id, mon + timedelta(days=2)))
        away = self.me("away.list", {"start": str(mon), "end": str(mon + timedelta(days=3))}, self.asha)["items"]
        self.assertEqual([(x["name"], "reason" in x) for x in away], [("Juma", False)])

    def test_what_asking_refuses(self):
        mon = monday(4)
        self.ask(self.juma, mon, mon + timedelta(days=1))
        with self.assertRaises(Conflict):
            self.ask(self.juma, mon + timedelta(days=1))
        with self.assertRaises(Conflict):
            self.ask(self.juma, monday(5), monday(5) + timedelta(days=30))  # more than is left
        with self.assertRaises(Invalid):
            self.ask(self.juma, mon + timedelta(days=5), mon + timedelta(days=6))  # a weekend
        with self.assertRaises(Invalid):
            self.ask(self.juma, date(YEAR, 12, 30), date(YEAR + 1, 1, 4))
        self.act("kind.update", {"id": self.annual["id"], "notice_days": 365})
        with self.assertRaises(Conflict):
            self.ask(self.juma, monday(6))
        self.ask(self.juma, monday(6), kind=self.sick, start_half=True)  # sick leave may go below zero
        with self.assertRaises(Conflict):
            self.me("team.decide", {"id": self.ask(self.asha, monday(7), kind=self.sick)["id"], "answer": "approve"},
                    self.asha)

    def test_deciding_is_for_the_manager_or_staff(self):
        r = self.ask(self.juma, monday(3))
        other = self.person("Other")
        self.join(other, self.shop)
        with self.assertRaises(NotFound):
            self.me("team.decide", {"id": r["id"], "answer": "approve"}, other)
        with self.assertRaises(Invalid):
            self.act("request.decide", {"id": r["id"], "answer": "reject"})  # a reason is needed
        no = self.act("request.decide", {"id": r["id"], "answer": "reject", "note": "Stock-taking that week"})
        self.assertEqual(no["status"], "rejected")
        with self.assertRaises(Conflict):
            self.me("team.decide", {"id": r["id"], "answer": "approve"}, self.asha)
        with self.assertRaises(Forbidden):
            self.call("leave.request.list", {}, self.juma, self.shop)

    def test_cancelling(self):
        r = self.ask(self.juma, monday(3))
        self.me("team.decide", {"id": r["id"], "answer": "approve"}, self.asha)
        with self.assertRaises(NotFound):
            self.me("mine.cancel", {"id": r["id"]}, self.asha)
        self.assertEqual(self.me("mine.cancel", {"id": r["id"]}, self.juma)["status"], "cancelled")
        with self.assertRaises(Conflict):
            self.me("mine.cancel", {"id": r["id"]}, self.juma)
        mine = {b["kind_name"]: b for b in self.me("mine.balances", {"year": YEAR}, self.juma)["items"]}
        self.assertEqual(mine["Annual"]["available"], "21.0")


class Staff(Base):
    def test_recorded_by_hr_and_the_year_closed(self):
        past = utc_today() - timedelta(days=60)
        r = self.act("request.create", {"person": str(self.juma.id), "kind": self.sick["id"],
                                        "start_on": str(past - timedelta(days=past.weekday())), "approve": True})
        self.assertEqual(r["status"], "approved")
        mon = monday(3)
        self.act("balance.set", {"person": str(self.juma.id), "kind": self.annual["id"], "year": YEAR,
                                 "adjustment": "-2", "note": "Took two unpaid days"})
        self.act("request.create", {"person": str(self.juma.id), "kind": self.annual["id"], "start_on": str(mon),
                                    "end_on": str(mon + timedelta(days=4)), "approve": True})
        self.assertEqual(self.act("year.close", {"year": YEAR})["carried"], 2)  # annual and sick
        nxt = {b["kind_name"]: b for b in self.act("balance.list", {"person": str(self.juma.id),
                                                                    "year": YEAR + 1})["items"]}
        self.assertEqual((nxt["Annual"]["carried"], nxt["Annual"]["available"]), ("5.0", "26.0"))  # 14 left, 5 carry
        self.assertEqual(self.act("year.close", {"year": YEAR})["carried"], 2)
        cal = self.act("calendar.show", {"start": str(mon), "end": str(mon + timedelta(days=7))})
        self.assertEqual([x["name"] for x in cal["leave"]], ["Juma"])

    def test_a_flow_decides_where_the_place_sets_one(self):
        self.call("approvals.flow.set", {"subject_type": "leave.request",
                                         "steps": [{"title": "Owner", "roles": ["owner"]}]}, self.boss, self.shop)
        r = self.ask(self.juma, monday(3))
        self.assertEqual(r["via"], "approvals")
        with self.assertRaises(Conflict):
            self.me("team.decide", {"id": r["id"], "answer": "approve"}, self.asha)
        waiting = self.call("approvals.request.waiting", {}, self.boss, self.shop)["items"]
        self.call("approvals.request.decide", {"id": waiting[0]["id"], "answer": "approve", "note": ""}, self.boss,
                  self.shop)
        self.assertEqual(self.act("request.show", {"id": r["id"]})["status"], "approved")

    def test_a_person_s_data(self):
        self.ask(self.juma, monday(3), reason="Wedding")
        with system_context(self.root.id) as ctx:
            self.assertEqual(personal.export(ctx, self.juma.id)["requests"][0]["reason"], "Wedding")
            personal.erase(ctx, self.juma.id)
            self.assertEqual(personal.export(ctx, self.juma.id)["requests"][0]["reason"], "")
