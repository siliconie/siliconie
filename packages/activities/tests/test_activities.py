from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import Job
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.activities.application import personal
from siliconie.activities.domain import entities as e
from siliconie.activities.domain import rules
from siliconie.activities.domain.errors import Rejected
from siliconie.activities.interface import api as activities

from support import ActivitiesTestCase

EAT = timezone(timedelta(hours=3))


def later(**delta):
    return (datetime.now(EAT) + timedelta(**delta)).isoformat()


class Layers(LayerTests):
    package = "siliconie.activities"


class Attacks(AttackTests):
    packages = ["activities"]


class Rules(SimpleTestCase):
    def test_times_need_their_time_zone(self):
        self.assertEqual(rules.due("2026-12-22T09:00:00+03:00").utcoffset(), timedelta(hours=3))
        for wrong in ("2026-12-22T09:00:00", "tomorrow"):
            with self.assertRaises(Rejected):
                rules.due(wrong)

    def test_only_calls_emails_and_messages_go_in_or_out(self):
        self.assertEqual(rules.direction(e.CALL, "in"), "in")
        for kind, value in ((e.MEETING, "in"), (e.CALL, "sideways")):
            with self.assertRaises(Rejected):
                rules.direction(kind, value)


class Base(ActivitiesTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        self.asha = self.call("contacts.contact.create", {"name": "Asha Juma"}, self.boss, self.shop)

    def add(self, data, by=None, place=None):
        return self.call("activities.activity.create", data, by or self.boss, place or self.shop)

    def act(self, operation, data, by=None):
        return self.call(f"activities.activity.{operation}", data, by or self.boss, self.shop)

    def list(self, by=None, place=None, **filters):
        return self.call("activities.activity.list", filters, by or self.boss, place or self.shop)["items"]


class Planning(Base):
    def test_a_call_about_a_contact(self):
        call = self.add({"kind": "call", "title": "Ask about the order", "subject_type": "contact",
                         "subject_id": self.asha["id"], "direction": "out", "due_at": later(hours=2),
                         "minutes": 15})
        self.assertEqual((call["status"], call["subject_title"], call["owner_name"], call["overdue"]),
                         ("open", "Asha Juma", "Boss", False))
        about = self.list(subject_type="contact", subject_id=self.asha["id"])
        self.assertEqual([a["title"] for a in about], ["Ask about the order"])
        done = self.act("done", {"id": call["id"], "outcome": "Will pay on Friday"})
        self.assertEqual((done["status"], done["outcome"], done["done_by_name"]),
                         ("done", "Will pay on Friday", "Boss"))
        again = self.act("done", {"id": call["id"], "outcome": "Something else"})
        self.assertEqual(again["outcome"], "Will pay on Friday")
        self.assertEqual([a["kind"] for a in activities.of_subject("contact", self.asha["id"])], ["call"])

    def test_notes_and_things_that_already_happened_are_kept_done(self):
        note = self.add({"kind": "note", "title": "Prefers calls after 5"})
        visit = self.add({"kind": "visit", "title": "Showroom", "done": True, "outcome": "Liked the blue one"})
        self.assertEqual((note["status"], visit["status"], visit["outcome"]), ("done", "done", "Liked the blue one"))
        with self.assertRaises(Conflict):
            self.act("reopen", {"id": note["id"]})

    def test_closed_ones_change_only_once_opened_again(self):
        task = self.add({"title": "Send the quote"})
        cancelled = self.act("cancel", {"id": task["id"], "reason": "They bought elsewhere"})
        self.assertEqual((cancelled["status"], cancelled["outcome"]), ("cancelled", "They bought elsewhere"))
        with self.assertRaises(Conflict):
            self.act("update", {"id": task["id"], "title": "Changed"})
        self.act("reopen", {"id": task["id"]})
        changed = self.act("update", {"id": task["id"], "title": "Send the new quote"})
        self.assertEqual((changed["status"], changed["title"], changed["outcome"]), ("open", "Send the new quote", ""))

    def test_what_is_refused(self):
        other, other_shop = self.owner("Other")
        theirs = self.call("contacts.contact.create", {"name": "Theirs"}, other, other_shop)
        stranger = self.person("Stranger")
        for data in ({"title": ""}, {"kind": "party", "title": "X"}, {"title": "X", "due_at": "2026-12-22T09:00"},
                     {"title": "X", "remind_minutes": 30}, {"title": "X", "subject_type": "planet", "subject_id": "1"},
                     {"title": "X", "subject_type": "contact", "subject_id": theirs["id"]},
                     {"title": "X", "owner": str(stranger.id)}, {"title": "X", "people": [str(stranger.id)]},
                     {"kind": "meeting", "title": "X", "direction": "in"}):
            with self.assertRaises(Invalid, msg=data):
                self.add(data)


class Lists(Base):
    def test_overdue_mine_and_counts(self):
        clerk = self.person("Clerk")
        self.join(clerk, self.shop)
        self.add({"title": "Late", "due_at": later(hours=-3)})
        self.add({"title": "Today", "due_at": later(hours=5)})
        self.add({"title": "Clerk's", "owner": str(clerk.id), "due_at": later(days=3)})
        self.add({"kind": "meeting", "title": "With the clerk", "people": [str(clerk.id)], "due_at": later(days=2)})
        self.assertEqual([a["title"] for a in self.list(overdue=True)], ["Late"])
        self.assertTrue(self.list(overdue=True)[0]["overdue"])
        self.assertEqual({a["title"] for a in self.list(mine=True, by=self.boss)},
                         {"Late", "Today", "With the clerk"})
        self.assertEqual(self.list(owner=str(clerk.id))[0]["title"], "Clerk's")
        self.assertEqual(self.call("activities.activity.counts", {}, self.boss, self.shop),
                         {"open": 3, "overdue": 1, "due_today": 1})


class Reminders(Base):
    def test_the_owner_is_reminded_once_unless_it_moved_or_closed(self):
        call = self.add({"kind": "call", "title": "Call Asha", "subject_type": "contact",
                         "subject_id": self.asha["id"], "due_at": later(hours=3), "remind_minutes": 30})
        self.run_reminders(call["id"])
        told = Notification.objects.filter(recipient_id=self.boss.id, type="activities.call")
        self.assertEqual([(n.title, n.body) for n in told], [("Call Asha", "About Asha Juma.")])
        moved = self.add({"title": "Moved", "due_at": later(hours=3), "remind_minutes": 30})
        self.act("update", {"id": moved["id"], "due_at": later(hours=6)})
        self.assertEqual(Job.objects.filter(operation="activities.activity.remind",
                                            input__id=moved["id"]).count(), 2)
        self.run_reminders(moved["id"])
        self.assertEqual(Notification.objects.filter(type="activities.task").count(), 1)  # the old one stays idle
        closed = self.add({"title": "Closed", "due_at": later(hours=3), "remind_minutes": 30})
        self.act("done", {"id": closed["id"]})
        self.run_reminders(closed["id"])
        self.assertEqual(Notification.objects.filter(title="Closed").count(), 0)


class Contacts(Base):
    def test_merging_contacts_moves_their_activities(self):
        twin = self.call("contacts.contact.create", {"name": "A. Juma"}, self.boss, self.shop)
        self.add({"title": "Follow up", "subject_type": "contact", "subject_id": twin["id"]})
        self.call("contacts.contact.merge", {"keep": self.asha["id"], "drop": twin["id"]}, self.boss, self.shop)
        self.assertEqual([a["title"] for a in self.list(subject_type="contact", subject_id=self.asha["id"])],
                         ["Follow up"])
        with self.assertRaises(Invalid):  # one merged away is no longer something to be about
            self.add({"title": "X", "subject_type": "contact", "subject_id": twin["id"]})


class Privacy(Base):
    def test_only_the_place_and_its_staff_see_its_activities(self):
        task = self.add({"title": "Ours"})
        other, other_shop = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("activities.activity.show", {"id": task["id"]}, other, other_shop)
        clerk = self.person("Clerk")
        self.join(clerk, self.shop)
        with self.assertRaises(Forbidden):
            self.list(clerk)
        self.grant(clerk, "manager", self.shop)
        self.assertEqual(len(self.list(clerk)), 1)

    def test_a_person_s_data(self):
        clerk = self.person("Clerk")
        self.join(clerk, self.shop)
        task = self.add({"kind": "meeting", "title": "Plan", "owner": str(clerk.id), "people": [str(self.boss.id)]})
        with system_context(self.root.id) as ctx:
            self.assertEqual([a["title"] for a in personal.export(ctx, clerk.id)["activities"]], ["Plan"])
            self.assertEqual(personal.erase(ctx, clerk.id), 1)
        kept = self.act("show", {"id": task["id"]})
        self.assertEqual((kept["owner"], kept["title"], [p["id"] for p in kept["people"]]),
                         (None, "Plan", [str(self.boss.id)]))
