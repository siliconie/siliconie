from datetime import date, datetime, timedelta, timezone

from django.test import SimpleTestCase

from siliconie.authority.interface import api as authority
from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.employment.application import papers, personal
from siliconie.employment.domain import rules
from siliconie.employment.domain.errors import Rejected
from siliconie.employment.interface import api as employment

from support import EmploymentTestCase


def utc_today():
    """Today as the packages count it: in UTC, not the machine's time zone."""
    return datetime.now(timezone.utc).date()


class Layers(LayerTests):
    package = "siliconie.employment"


class Attacks(AttackTests):
    packages = ["employment"]


class Rules(SimpleTestCase):
    def test_numbers_and_windows(self):
        self.assertEqual(rules.next_number("EMP-", 7), "EMP-0007")
        for wrong in ("", "a b", "x" * 31, "-lead"):
            with self.assertRaises(Rejected):
                rules.number(wrong)
        with self.assertRaises(Rejected):
            rules.window(date(2027, 2, 1), date(2027, 1, 1))


class Base(EmploymentTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        job = self.call("positions.job.create", {"title": "Cashier"}, self.boss, self.shop)
        lead = self.call("positions.job.create", {"title": "Head cashier"}, self.boss, self.shop)
        self.head = self.call("positions.position.create", {"job": lead["id"], "roles": ["manager"]}, self.boss,
                              self.shop)
        self.till = self.call("positions.position.create", {"job": job["id"], "reports_to": self.head["id"],
                                                            "headcount": 2}, self.boss, self.shop)
        self.asha, self.juma = self.person("Asha"), self.person("Juma")

    def act(self, operation, data, by=None):
        return self.call(f"employment.{operation}", data, by or self.boss, self.shop)

    def hire(self, person, position, **more):
        return self.act("hire", {"person": str(person.id), "position": position["id"], **more})

    def roles(self, person):
        return set(authority.roles_of(person.id, self.id_of(self.shop)))


class Hiring(Base):
    def test_hire_gives_the_seat_its_roles_and_a_manager(self):
        head = self.hire(self.asha, self.head, national_id="19900101-1", work_email="Asha@Shop.co.tz")
        self.assertEqual((head["number"], head["status"], head["work_email"], head["national_id"]),
                         ("EMP-0001", "active", "asha@shop.co.tz", "19900101-1"))
        self.assertIn("manager", self.roles(self.asha))
        till = self.hire(self.juma, self.till, type="part_time")
        self.assertEqual(till["number"], "EMP-0002")
        self.assertEqual(till["employments"][0]["manager"], str(self.asha.id))  # whoever holds the seat above
        self.assertEqual(till["history"][0]["kind"], "hired")
        self.assertEqual([h["name"] for h in self.call("positions.position.show", {"id": self.till["id"]},
                                                       self.boss, self.shop)["holders"]], ["Juma"])
        self.assertTrue(employment.employed(self.id_of(self.shop), self.juma.id))
        self.assertEqual(employment.manager_of(self.id_of(self.shop), self.juma.id), self.asha.id)
        team = self.call("employment.me.team", {}, self.asha, self.shop, audience="member")["items"]
        self.assertEqual([x["name"] for x in team], ["Juma"])

    def test_what_hiring_refuses(self):
        self.hire(self.asha, self.head)
        with self.assertRaises(Conflict):  # one seat
            self.hire(self.juma, self.head)
        with self.assertRaises(Conflict):  # already employed here
            self.hire(self.asha, self.till)
        third = self.person("Third")
        self.hire(self.juma, self.till, number="T-9")
        with self.assertRaises(Invalid):
            self.hire(third, self.till, number="t-9")
        self.call("positions.position.update", {"id": self.till["id"], "status": "frozen"}, self.boss, self.shop)
        with self.assertRaises(Conflict):
            self.hire(third, self.till)
        self.call("positions.position.update", {"id": self.till["id"], "status": "open"}, self.boss, self.shop)
        for bad in ({"type": "gig"}, {"manager": str(third.id)}, {"birth_day": "2999-01-01"}):
            with self.assertRaises(Invalid, msg=bad):
                self.hire(third, self.till, **bad)

    def test_staff_list_and_privacy(self):
        self.hire(self.asha, self.head, national_id="X1")
        self.hire(self.juma, self.till)
        self.assertEqual([x["name"] for x in self.act("employee.list", {"text": "jum"})["items"]], ["Juma"])
        clerk = self.person("Clerk")
        self.join(clerk, self.shop)
        self.grant(clerk, "manager", self.shop)
        rows = self.call("employment.employee.list", {}, clerk, self.shop)["items"]
        shown = self.call("employment.employee.show", {"id": rows[0]["id"]}, clerk, self.shop)
        self.assertNotIn("national_id", shown)
        self.assertNotIn("warnings", shown)
        with self.assertRaises(Forbidden):
            self.call("employment.hire", {"person": str(clerk.id), "position": self.till["id"]}, clerk, self.shop)
        other, other_shop = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("employment.employee.show", {"id": rows[0]["id"]}, other, other_shop)


class Moving(Base):
    def test_roles_follow_the_seat(self):
        x = self.hire(self.juma, self.till)
        self.assertNotIn("manager", self.roles(self.juma))
        moved = self.act("employment.move", {"id": x["employments"][0]["id"], "position": self.head["id"]})
        self.assertEqual((moved["position_title"], moved["roles_given"]), ("Head cashier", ["manager"]))
        self.assertIn("manager", self.roles(self.juma))
        self.act("employment.move", {"id": moved["id"], "position": self.till["id"]})
        self.assertNotIn("manager", self.roles(self.juma))
        history = self.act("employee.show", {"id": x["id"]})["history"]
        self.assertEqual([h["kind"] for h in history], ["hired", "moved", "moved"])

    def test_a_position_changing_its_roles(self):
        x = self.hire(self.asha, self.head)
        self.call("positions.position.update", {"id": self.head["id"], "roles": []}, self.boss, self.shop)
        self.assertNotIn("manager", self.roles(self.asha))  # taken back on its own
        self.call("positions.position.update", {"id": self.head["id"], "roles": ["manager"]}, self.boss, self.shop)
        self.assertNotIn("manager", self.roles(self.asha))  # new roles wait for someone to give them
        self.assertEqual(self.act("roles.sync", {"position": self.head["id"]})["given"], 1)
        self.assertIn("manager", self.roles(self.asha))
        self.assertEqual(self.act("employee.show", {"id": x["id"]})["employments"][0]["roles_given"], ["manager"])

    def test_a_role_held_already_stays_when_they_leave(self):
        self.join(self.asha, self.shop)
        self.grant(self.asha, "manager", self.shop)
        x = self.hire(self.asha, self.head)
        self.assertEqual(x["employments"][0]["roles_given"], [])
        self.act("employment.end", {"id": x["employments"][0]["id"], "reason": "resigned"})
        self.assertIn("manager", self.roles(self.asha))

    def test_suspend_reactivate_and_end(self):
        x = self.hire(self.asha, self.head)
        m = x["employments"][0]["id"]
        with self.assertRaises(Invalid):
            self.act("employment.suspend", {"id": m})
        self.act("employment.suspend", {"id": m, "note": "Cash shortage being looked into"})
        self.assertNotIn("manager", self.roles(self.asha))
        self.act("employment.reactivate", {"id": m})
        self.assertIn("manager", self.roles(self.asha))
        ended = self.act("employment.end", {"id": m, "reason": "resigned", "note": "Moving to Arusha"})
        self.assertEqual((ended["status"], ended["end_reason"]), ("ended", "resigned"))
        self.assertNotIn("manager", self.roles(self.asha))
        self.assertEqual(self.act("employee.show", {"id": x["id"]})["status"], "left")
        again = self.hire(self.asha, self.till)  # rehired: the same record and number
        self.assertEqual((again["id"], again["number"], again["status"]), (x["id"], x["number"], "active"))
        self.assertEqual(len(again["employments"]), 2)


class Papers(Base):
    def test_contracts_take_over_and_expire(self):
        x = self.hire(self.juma, self.till, start_on=str(utc_today() - timedelta(days=100)),
                      contract={"kind": "probation", "end_on": str(utc_today() + timedelta(days=80)),
                                "activate": True})
        m = x["employments"][0]["id"]
        self.assertEqual(x["contracts"][0]["status"], "active")
        with self.assertRaises(Invalid):
            self.act("contract.add", {"employment": m, "kind": "fixed_term"})
        fixed = self.act("contract.add", {"employment": m, "kind": "fixed_term", "title": "Year one",
                                          "start_on": str(utc_today() - timedelta(days=10)),
                                          "end_on": str(utc_today() - timedelta(days=1))})
        self.act("contract.update", {"id": fixed["id"], "terms": "TZS 600,000 a month"})
        self.act("contract.activate", {"id": fixed["id"]})  # the expiry job runs at once: it ended yesterday
        shown = {c["title"] or c["kind"]: c for c in self.act("employee.show", {"id": x["id"]})["contracts"]}
        self.assertEqual((shown["probation"]["status"], shown["Year one"]["status"]), ("ended", "ended"))
        with self.assertRaises(Conflict):
            self.act("contract.update", {"id": fixed["id"], "terms": "x"})

    def test_ending_soon_and_the_manager_told(self):
        self.hire(self.asha, self.head)
        x = self.hire(self.juma, self.till, contract={"kind": "fixed_term", "activate": True,
                                                      "end_on": str(utc_today() + timedelta(days=20))})
        found = self.act("contract.ending", {"ending_within_days": 30})["items"]
        self.assertEqual([c["name"] for c in found], ["Juma"])
        with system_context(self.id_of(self.shop)) as ctx:
            self.assertEqual(papers.remind(ctx, x["contracts"][0]["id"], x["contracts"][0]["end_on"]), "told")
        self.settle()
        self.assertTrue(Notification.objects.filter(type="employment.contract_ending",
                                                    recipient_id=self.asha.id).exists())

    def test_warnings_seen_and_acknowledged_by_the_employee(self):
        x = self.hire(self.juma, self.till)
        w = self.act("warning.issue", {"employee": x["id"], "level": "written", "reason": "Late three times",
                                       "expires_on": str(utc_today() + timedelta(days=180))})
        self.assertTrue(w["live"])
        self.assertTrue(Notification.objects.filter(type="employment.warning", recipient_id=self.juma.id).exists())
        mine = self.call("employment.me.show", {}, self.juma, self.shop, audience="member")
        self.assertEqual(mine["warnings"][0]["reason"], "Late three times")
        with self.assertRaises(NotFound):
            self.call("employment.warning.acknowledge", {"id": w["id"]}, self.asha, self.shop, audience="member")
        done = self.call("employment.warning.acknowledge", {"id": w["id"]}, self.juma, self.shop, audience="member")
        self.assertIsNotNone(done["acknowledged_at"])
        self.call("employment.me.update", {"emergency_name": "Mama Juma", "emergency_phone": "+255 712 000 111"},
                  self.juma, self.shop, audience="member")
        self.assertEqual(self.act("employee.show", {"id": x["id"]})["emergency_name"], "Mama Juma")

    def test_a_person_s_data(self):
        x = self.hire(self.juma, self.till, national_id="N-1", birth_day="1995-05-05")
        with system_context(self.root.id) as ctx:
            out = personal.export(ctx, self.juma.id)["staff_records"][0]
            self.assertEqual((out["national_id"], out["employments"][0]["status"]), ("N-1", "active"))
            personal.erase(ctx, self.juma.id)
        kept = self.act("employee.show", {"id": x["id"]})
        self.assertEqual((kept["national_id"], kept["birth_day"], kept["status"]), ("", None, "active"))
