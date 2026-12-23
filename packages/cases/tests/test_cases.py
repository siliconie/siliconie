from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, types
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from siliconie.cases.application import personal
from siliconie.cases.domain import entities as e
from siliconie.cases.domain import rules
from siliconie.cases.domain.errors import Refused
from siliconie.cases.interface import api as cases

from support import CasesTestCase


def hours(value):
    return timedelta(hours=value)


def at(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


class Layers(LayerTests):
    package = "siliconie.cases"


class Attacks(AttackTests):
    packages = ["cases"]


class Rules(SimpleTestCase):
    def test_how_a_case_moves(self):
        now = datetime.now(timezone.utc)
        c = e.Case(id=None, container_id=None, number=1, title="X")
        rules.move(c, e.OPEN, now)
        self.assertEqual((c.status, c.responded_at), (e.OPEN, now))
        with self.assertRaises(Refused):
            rules.move(c, e.CLOSED, now)
        rules.move(c, e.RESOLVED, now)
        rules.move(c, e.CLOSED, now)
        rules.move(c, e.OPEN, now)
        self.assertEqual((c.status, c.resolved_at, c.closed_at), (e.OPEN, None, None))

    def test_targets_come_from_the_setting_or_the_defaults(self):
        self.assertEqual(rules.targets({"urgent": [2, 6]}, e.URGENT), (2.0, 6.0))
        self.assertEqual(rules.targets({"urgent": "soon"}, e.URGENT), (1.0, 4.0))
        self.assertEqual(rules.targets(None, e.LOW), (24.0, 72.0))


class Base(CasesTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.shop = self.owner("Boss")
        self.agent = self.person("Agent")
        self.join(self.agent, self.shop)
        self.grant(self.agent, "manager", self.shop)
        self.asha = self.call("contacts.contact.create", {"name": "Asha Juma"}, self.boss, self.shop)

    def open(self, data, by=None):
        return self.call("cases.case.open", data, by or self.boss, self.shop)

    def act(self, operation, data, by=None):
        return self.call(f"cases.case.{operation}", data, by or self.boss, self.shop)

    def list(self, by=None, **filters):
        return self.call("cases.case.list", filters, by or self.boss, self.shop)["items"]

    def setting(self, key, value):
        self.call("kernel.settings.set", {"key": key, "value": value}, self.boss, self.shop)


class Handling(Base):
    def test_a_complaint_about_a_contact_from_new_to_closed(self):
        c = self.open({"title": "Parcel arrived broken", "priority": "urgent", "category": "Delivery",
                       "subject_type": "contact", "subject_id": self.asha["id"], "assignee": str(self.agent.id)})
        self.assertEqual((c["number"], c["status"], c["category"], c["subject_title"], c["assignee_name"]),
                         (1, "new", "delivery", "Asha Juma", "Agent"))
        self.assertEqual(at(c["respond_by"]) - at(c["created_at"]), hours(1))
        self.assertEqual(at(c["resolve_by"]) - at(c["created_at"]), hours(4))
        self.assertEqual(self.open({"title": "Second"})["number"], 2)
        opened = self.act("move", {"id": c["id"], "status": "open"}, self.agent)
        self.assertIsNotNone(opened["responded_at"])
        with self.assertRaises(Conflict):
            self.act("move", {"id": c["id"], "status": "closed"})
        self.act("move", {"id": c["id"], "status": "pending"})
        done = self.act("move", {"id": c["id"], "status": "resolved", "resolution": "Sent a new one"})
        self.assertEqual(done["resolution"], "Sent a new one")
        self.act("move", {"id": c["id"], "status": "closed"})
        with self.assertRaises(Conflict):
            self.act("update", {"id": c["id"], "title": "Changed"})
        shown = self.call("cases.case.show", {"number": 1}, self.boss, self.shop)
        self.assertEqual([n["text"] for n in shown["notes"] if n["kind"] == "status"],
                         ["open", "pending", "resolved", "closed"])
        self.assertEqual([x["number"] for x in cases.of_subject("contact", self.asha["id"])], [1])

    def test_a_new_priority_sets_new_targets(self):
        c = self.open({"title": "Slow", "priority": "low"})
        self.assertEqual(at(c["resolve_by"]) - at(c["created_at"]), hours(72))
        self.setting("cases.targets", {"high": [2, 10]})
        changed = self.act("update", {"id": c["id"], "priority": "high"})
        self.assertEqual(at(changed["resolve_by"]) - at(c["created_at"]), hours(10))

    def test_notes_lists_and_counts(self):
        c = self.open({"title": "Refund", "priority": "urgent"})
        self.open({"title": "Question", "assignee": str(self.agent.id)})
        self.call("cases.note.add", {"id": c["id"], "text": "Called the bank"}, self.agent, self.shop)
        notes = self.call("cases.case.show", {"id": c["id"]}, self.boss, self.shop)["notes"]
        self.assertEqual([(n["text"], n["author_name"]) for n in notes], [("Called the bank", "Agent")])
        self.assertEqual([x["title"] for x in self.list(unassigned=True)], ["Refund"])
        self.assertEqual([x["title"] for x in self.list(self.agent, mine=True)], ["Question"])
        self.assertEqual([x["title"] for x in self.list(text="#1")], ["Refund"])
        self.assertEqual(self.call("cases.case.counts", {}, self.boss, self.shop),
                         {"open": 2, "unassigned": 1, "urgent": 1, "late": 0})

    def test_what_is_refused(self):
        stranger = self.person("Stranger")
        for data in ({"title": ""}, {"title": "X", "priority": "whenever"}, {"title": "X", "assignee": str(stranger.id)},
                     {"title": "X", "subject_type": "contact", "subject_id": "nope"}):
            with self.assertRaises(Invalid, msg=data):
                self.open(data)


class Escalation(Base):
    def test_a_missed_target_is_kept_and_escalated_once(self):
        self.setting("cases.escalate_to", [str(self.boss.id)])
        c = self.open({"title": "Down", "priority": "urgent", "assignee": str(self.agent.id)})
        self.run_checks(c["id"], at(c["created_at"]) + hours(2))  # past responding, not resolving
        late = self.act("show", {"id": c["id"]})
        self.assertEqual((late["respond_missed"], late["resolve_missed"], late["level"]), (True, False, 1))
        told = Notification.objects.filter(type="cases.escalated").values_list("recipient_id", flat=True)
        self.assertEqual(set(told), {self.agent.id, self.boss.id})
        self.run_checks(c["id"], at(c["created_at"]) + hours(2))
        self.assertEqual(self.act("show", {"id": c["id"]})["level"], 1)
        self.assertEqual(Notification.objects.filter(type="cases.assigned", recipient_id=self.agent.id).count(), 1)

    def test_targets_met_in_time_are_not_escalated(self):
        c = self.open({"title": "Quick", "priority": "urgent"})
        self.act("move", {"id": c["id"], "status": "resolved"})
        self.run_checks(c["id"], at(c["created_at"]) + hours(5))
        self.assertEqual(self.act("show", {"id": c["id"]})["level"], 0)

    def test_escalating_by_hand(self):
        c = self.open({"title": "Angry customer", "assignee": str(self.agent.id)})
        up = self.act("escalate", {"id": c["id"], "reason": "Wants the manager"})
        self.assertEqual(up["level"], 1)
        self.assertTrue(Notification.objects.filter(type="cases.escalated", recipient_id=self.agent.id).exists())


class Confidential(Base):
    def test_only_its_handler_and_those_allowed_see_it(self):
        secret = self.open({"title": "Grievance", "confidential": True})
        self.open({"title": "Ordinary"})
        self.assertEqual([x["title"] for x in self.list(self.agent)], ["Ordinary"])
        with self.assertRaises(NotFound):
            self.act("show", {"id": secret["id"]}, self.agent)
        self.act("assign", {"id": secret["id"], "assignee": str(self.agent.id)})
        self.assertEqual(len(self.list(self.agent)), 2)
        self.assertEqual(len(self.list()), 2)  # the owner may see confidential cases


class Members(Base):
    def test_a_member_raises_follows_and_answers_their_own(self):
        asha = self.person("Asha")
        self.join(asha, self.shop)
        made = self.call("cases.mine.raise", {"title": "My payment failed", "priority": "high"}, asha, self.shop,
                         audience="member")
        self.assertNotIn("assignee", made)
        staff_view = self.act("show", {"id": made["id"]})
        self.assertEqual(staff_view["raised_by_name"], "Asha")
        self.act("move", {"id": made["id"], "status": "resolved", "resolution": "Refunded"})
        self.assertTrue(Notification.objects.filter(type="cases.resolved", recipient_id=asha.id).exists())
        closed = self.call("cases.mine.answer", {"id": made["id"]}, asha, self.shop, audience="member")
        self.assertEqual(closed["status"], "closed")
        mine = self.call("cases.mine.list", {}, asha, self.shop, audience="member")["items"]
        self.assertEqual([c["title"] for c in mine], ["My payment failed"])
        other = self.person("Other")
        self.join(other, self.shop)
        with self.assertRaises(NotFound):
            self.call("cases.mine.show", {"id": made["id"]}, other, self.shop, audience="member")
        thread = types.serving("thread.subject", "case")
        self.assertTrue(thread.can_take_part(self.ctx(asha, self.shop), made["id"]))
        self.assertFalse(thread.can_take_part(self.ctx(other, self.shop), made["id"]))

    def test_a_place_may_take_no_cases_from_members(self):
        asha = self.person("Asha")
        self.join(asha, self.shop)
        self.setting("cases.members_may_raise", False)
        with self.assertRaises(Forbidden):
            self.call("cases.mine.raise", {"title": "X"}, asha, self.shop, audience="member")


class Contacts(Base):
    def test_merging_contacts_moves_their_cases(self):
        twin = self.call("contacts.contact.create", {"name": "A. Juma"}, self.boss, self.shop)
        self.open({"title": "Billing", "subject_type": "contact", "subject_id": twin["id"]})
        self.call("contacts.contact.merge", {"keep": self.asha["id"], "drop": twin["id"]}, self.boss, self.shop)
        self.assertEqual([c["title"] for c in self.list(subject_type="contact", subject_id=self.asha["id"])],
                         ["Billing"])


class Privacy(Base):
    def test_other_places_and_a_person_s_data(self):
        c = self.open({"title": "Ours", "raised_by": str(self.agent.id)})
        other, other_shop = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("cases.case.show", {"id": c["id"]}, other, other_shop)
        with system_context(self.root.id) as ctx:
            self.assertEqual([x["title"] for x in personal.export(ctx, self.agent.id)["cases_raised"]], ["Ours"])
            personal.erase(ctx, self.agent.id)
        kept = self.act("show", {"id": c["id"]})
        self.assertEqual((kept["raised_by"], kept["title"]), (None, "Ours"))


class ContactForm(Base):
    def write(self, data, by=None, address="203.0.113.9"):
        import json
        from django.core.serializers.json import DjangoJSONEncoder
        from siliconie.kernel import Credentials, Request, execute
        with self.captureOnCommitCallbacks(execute=True):
            values = {"authorization": f"Bearer token-{by.id}"} if by else {}
            out = execute(Request(operation="cases.contact", input={"place": str(self.id_of(self.shop)), **data},
                                  container=self.root.id, audience="member", credentials=Credentials(values, address)))
        self.settle()
        return json.loads(json.dumps(out.data, cls=DjangoJSONEncoder))

    def test_a_message_from_anyone_becomes_a_case_once_the_place_takes_them(self):
        message = {"name": "Neema Ally", "email": "Neema@Example.com", "subject": "Training for my team",
                   "message": "We are eight people.", "details": {"preferred_date": "2027-02-01"}}
        with self.assertRaises(Forbidden):
            self.write(message)
        self.setting("cases.contact_form", True)
        got = self.write(message)
        self.assertTrue(got["received"])
        case = next(c for c in self.list() if c["number"] == got["number"])
        self.assertEqual((case["title"], case["channel"], case["contact"], case["raised_by"]),
                         ("Training for my team", "contact_form", {"name": "Neema Ally", "email": "neema@example.com"},
                          None))
        self.assertIn("preferred_date: 2027-02-01", case["description"])
        self.assertIsNotNone(case["respond_by"])

    def test_bad_messages_robots_and_too_many(self):
        self.setting("cases.contact_form", True)
        for bad in ({"name": "", "email": "a@b.co", "message": "Hi"}, {"name": "X", "message": "Hi"},
                    {"name": "X", "email": "nope", "message": "Hi"}, {"name": "X", "phone": "0712", "message": " "}):
            with self.assertRaises(Invalid):
                self.write(bad, address="198.51.100.7")
        before = len(self.list())
        self.assertEqual(self.write({"name": "Bot", "email": "b@b.co", "message": "Buy", "website": "x"}),
                         {"received": True})
        self.assertEqual(len(self.list()), before)
        for _ in range(5):
            self.write({"name": "Juma", "phone": "+255712000000", "message": "Call me"}, address="192.0.2.50")
        from siliconie.kernel import Limited
        with self.assertRaises(Limited):
            self.write({"name": "Juma", "phone": "+255712000000", "message": "Again"}, address="192.0.2.50")
