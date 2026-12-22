from datetime import date, datetime, timedelta, timezone
from unittest import mock

from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.attendance.application import personal
from siliconie.attendance.domain import rules
from siliconie.attendance.domain.entities import Day
from siliconie.attendance.interface import api as attendance

from support import AttendanceTestCase

MONDAY = date(2026, 11, 30)  # in Dar es Salaam, three hours ahead of UTC


def at(day: date, hhmm: str) -> datetime:
    """A local time in Dar es Salaam, as UTC."""
    h, m = map(int, hhmm.split(":"))
    return datetime(day.year, day.month, day.day, h, m, tzinfo=timezone.utc) - timedelta(hours=3)


class Layers(LayerTests):
    package = "siliconie.attendance"


class Attacks(AttackTests):
    packages = ["attendance"]


class Rules(SimpleTestCase):
    def test_worked_and_late(self):
        d = Day(id=None, container_id=None, person_id=None, day=MONDAY, check_in_at=at(MONDAY, "08:00"),
                check_out_at=at(MONDAY, "17:30"), break_minutes=60)
        self.assertEqual(rules.worked(d), 510)
        self.assertEqual(rules.lateness(at(MONDAY, "08:09"), at(MONDAY, "08:00"), 10), 0)
        self.assertEqual(rules.lateness(at(MONDAY, "08:25"), at(MONDAY, "08:00"), 10), 25)
        with self.assertRaises(Exception):
            rules.check_times(at(MONDAY, "09:00"), at(MONDAY, "08:00"), "present")


class Base(AttendanceTestCase):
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

    def clock(self, moment):
        return mock.patch.multiple("siliconie.attendance.application.days", now=lambda: moment)

    def me(self, operation, data, who, when=None):
        if when is None:
            return self.call(f"attendance.{operation}", data, who, self.shop, audience="member")
        with self.clock(when), mock.patch("siliconie.attendance.application.ports.now", lambda: when):
            return self.call(f"attendance.{operation}", data, who, self.shop, audience="member")

    def act(self, operation, data, by=None):
        return self.call(f"attendance.{operation}", data, by or self.boss, self.shop)

    def work(self, who, day, arrive, leave):
        self.me("me.check_in", {"where": "Kariakoo shop"}, who, at(day, arrive))
        return self.me("me.check_out", {}, who, at(day, leave))


class Checking(Base):
    def test_a_day_at_work(self):
        came = self.me("me.check_in", {"where": "Kariakoo shop"}, self.juma, at(MONDAY, "08:25"))
        self.assertEqual((came["status"], came["late_minutes"], came["day"]), ("late", 25, str(MONDAY)))
        with self.assertRaises(Conflict):
            self.me("me.check_in", {}, self.juma, at(MONDAY, "09:00"))
        left = self.me("me.check_out", {}, self.juma, at(MONDAY, "18:25"))
        self.assertEqual(left["minutes"], 600)
        with self.assertRaises(Conflict):
            self.me("me.check_out", {}, self.juma, at(MONDAY, "18:30"))
        with self.assertRaises(Conflict):
            self.me("me.check_in", {}, self.juma, at(MONDAY, "19:00"))  # the day is kept
        on_time = self.me("me.check_in", {}, self.juma, at(MONDAY + timedelta(days=1), "08:05"))
        self.assertEqual(on_time["status"], "present")

    def test_a_shift_sets_the_start(self):
        crew = self.call("roster.crew.add", {"person": str(self.juma.id), "name": "Juma"}, self.boss, self.shop)
        self.call("roster.shift.add", {"crew": crew["id"], "starts_at": at(MONDAY, "14:00").isoformat(),
                                       "ends_at": at(MONDAY, "22:00").isoformat()}, self.boss, self.shop)
        came = self.me("me.check_in", {}, self.juma, at(MONDAY, "13:55"))
        self.assertEqual(came["status"], "present")  # 08:00 would make this late

    def test_forgetting_to_check_out(self):
        self.me("me.check_in", {}, self.juma, at(MONDAY, "08:00"))
        with self.assertRaises(Conflict):
            self.me("me.check_out", {}, self.juma, at(MONDAY + timedelta(days=1), "08:00"))
        fixed = self.act("day.record", {"person": str(self.juma.id), "day": str(MONDAY),
                                        "check_out_at": at(MONDAY, "17:00").isoformat(), "note": "Forgot"})
        self.assertEqual((fixed["minutes"], fixed["source"], fixed["status"]), (540, "staff", "present"))
        with self.assertRaises(Invalid):
            self.act("day.record", {"person": str(self.juma.id), "day": str(MONDAY),
                                    "check_out_at": at(MONDAY, "07:00").isoformat()})
        with self.assertRaises(Forbidden):
            self.call("attendance.day.record", {"person": str(self.boss.id), "day": str(MONDAY)}, self.juma,
                      self.shop)


class Claims(Base):
    def test_overtime_goes_to_the_manager(self):
        self.work(self.juma, MONDAY, "08:00", "18:30")  # 630 minutes, 150 beyond a day
        with self.assertRaises(Conflict):
            self.me("me.overtime.ask", {"day": str(MONDAY), "minutes": 160, "reason": "Stock count"}, self.juma)
        o = self.me("me.overtime.ask", {"day": str(MONDAY), "minutes": 150, "reason": "Stock count"}, self.juma)
        self.assertEqual((o["status"], o["approver_name"]), ("pending", "Asha"))
        self.assertTrue(Notification.objects.filter(type="attendance.asked", recipient_id=self.asha.id).exists())
        with self.assertRaises(Conflict):
            self.me("me.overtime.ask", {"day": str(MONDAY), "minutes": 10, "reason": "Again"}, self.juma)
        with self.assertRaises(Invalid):
            self.me("team.overtime.decide", {"id": o["id"], "answer": "reject"}, self.asha)
        done = self.me("team.overtime.decide", {"id": o["id"], "answer": "approve"}, self.asha)
        self.assertEqual(done["status"], "approved")
        self.assertTrue(Notification.objects.filter(type="attendance.decided", recipient_id=self.juma.id).exists())

    def test_a_timesheet(self):
        for n, arrive in enumerate(["08:00", "08:40", "08:00"]):
            self.work(self.juma, MONDAY + timedelta(days=n), arrive, "17:00")
        friday = MONDAY + timedelta(days=4)
        self.call("leave.kind.create", {"name": "Annual", "days_a_year": "21"}, self.boss, self.shop)
        kind = self.call("leave.kind.list", {}, self.boss, self.shop)["items"][0]
        self.call("leave.request.create", {"person": str(self.juma.id), "kind": str(kind["id"]),
                                           "start_on": str(friday), "approve": True}, self.boss, self.shop)
        s = self.me("me.sheet.start", {"start": str(MONDAY), "end": str(MONDAY + timedelta(days=6))}, self.juma)
        self.assertEqual((s["days_worked"], s["days_late"], s["days_absent"], s["days_off"], s["minutes"]),
                         (3, 1, 1, 1, 3 * 540 - 40))
        with self.assertRaises(Conflict):
            self.me("me.sheet.start", {"start": str(MONDAY + timedelta(days=2)), "end": str(friday)}, self.juma)
        sent = self.me("me.sheet.submit", {"id": s["id"]}, self.juma)
        self.assertEqual((sent["status"], sent["approver_name"]), ("submitted", "Asha"))
        with self.assertRaises(Conflict):  # its days are held
            self.act("day.record", {"person": str(self.juma.id), "day": str(MONDAY), "note": "x"})
        back = self.me("team.sheet.decide", {"id": s["id"], "answer": "reject", "note": "Tuesday is wrong"},
                       self.asha)
        self.assertEqual(back["status"], "rejected")
        self.act("day.record", {"person": str(self.juma.id), "day": str(MONDAY + timedelta(days=1)),
                                "status": "present", "note": "Was at the bank for the shop"})
        self.me("me.sheet.submit", {"id": s["id"]}, self.juma)
        with self.assertRaises(Conflict):
            self.me("team.sheet.decide", {"id": s["id"], "answer": "approve"}, self.juma)
        ok = self.act("sheet.decide", {"id": s["id"], "answer": "approve"})
        self.assertEqual((ok["status"], ok["days_late"]), ("approved", 0))
        self.assertEqual([x["person"] for x in attendance.approved_sheets(self.id_of(self.shop), MONDAY, friday)],
                         [self.juma.id])
        report = {r["name"]: r for r in self.act("report.show", {"start": str(MONDAY),
                                                                 "end": str(friday)})["items"]}
        self.assertEqual((report["Juma"]["days_worked"], report["Asha"]["days_absent"]), (3, 5))
        reopened = self.act("sheet.reopen", {"id": s["id"], "note": "Payroll found an error"})
        self.assertEqual(reopened["status"], "rejected")

    def test_others_cannot_touch_it(self):
        self.work(self.juma, MONDAY, "08:00", "17:00")
        s = self.me("me.sheet.start", {"start": str(MONDAY), "end": str(MONDAY)}, self.juma)
        with self.assertRaises(NotFound):
            self.me("me.sheet.submit", {"id": s["id"]}, self.asha)
        self.me("me.sheet.submit", {"id": s["id"]}, self.juma)
        other = self.person("Other")
        self.join(other, self.shop)
        with self.assertRaises(NotFound):
            self.me("team.sheet.decide", {"id": s["id"], "answer": "approve"}, other)

    def test_a_person_s_data(self):
        self.work(self.juma, MONDAY, "08:00", "17:00")
        with system_context(self.root.id) as ctx:
            self.assertEqual(personal.export(ctx, self.juma.id)["days"][0]["where_in"], "Kariakoo shop")
            personal.erase(ctx, self.juma.id)
            self.assertEqual(personal.export(ctx, self.juma.id)["days"][0]["where_in"], "")
