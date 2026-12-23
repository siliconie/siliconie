from contextlib import ExitStack
from datetime import timedelta
from uuid import UUID

from django.utils import timezone

from siliconie.events.infrastructure import models as m
from siliconie.kernel import Conflict, Invalid, NotFound, plugin, registry
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import Job
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification
from siliconie.payments.interface.providers import Provider, Started

from support import EventsTestCase


@plugin("till")
class Till(Provider):
    """A provider whose payer confirms at once, or later."""

    label = "Till"
    methods = ("mobile_money",)

    def __init__(self):
        self.answer, self.charges = "succeeded", []

    def collect(self, ctx, charge):
        self.charges.append(charge)
        return Started(provider_ref=f"t-{str(charge.id)[:8]}", status=self.answer)


class Layers(LayerTests):
    package = "siliconie.events"


class Attacks(AttackTests):
    packages = ["events"]


def soon(days=7, hours=0):
    return (timezone.now() + timedelta(days=days, hours=hours)).isoformat()


class EventTests(EventsTestCase):
    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.club = self.owner("Boss")
        self.fan = self.person("Fan")
        self.join(self.fan, self.club)

    def manage(self, op, data=None):
        return self.call(f"events.{op}", data, self.boss, self.club)

    def member(self, op, data=None, who=None):
        return self.call(f"events.{op}", data, who or self.fan, self.club, audience="member")

    def published(self, **extra):
        made = self.manage("event.create", {"title": "Launch night", "starts_at": soon(), "ends_at": soon(7, 3),
                                            "venue": "Mlimani City Hall", "online_url": "https://meet.example/x",
                                            "tickets": [{"name": "Free", "quantity": 3, "per_order": 2}], **extra})
        return self.manage("event.publish", {"id": made["id"]})

    def test_a_free_seat_is_confirmed_with_passes_and_counted_at_the_door(self):
        ev = self.published()
        self.assertEqual(self.member("place.list")["items"][0]["id"], ev["id"])
        before = self.member("place.show", {"id": ev["id"]})
        self.assertNotIn("online_url", before)  # only for people holding a seat
        r = self.member("event.register", {"ticket": ev["tickets"][0]["id"], "seats": 2})
        self.assertEqual((r["status"], len(r["passes"])), ("confirmed", 2))
        after = self.member("place.show", {"id": ev["id"]})
        self.assertEqual((after["online_url"], after["tickets"][0]["left"]), ("https://meet.example/x", 1))
        self.assertTrue(Notification.objects.filter(type="events.event", recipient_id=self.fan.id).exists())

        with self.assertRaises(Invalid) as more:
            self.member("event.register", {"ticket": ev["tickets"][0]["id"]})  # two per person
        self.assertEqual(more.exception.fields, {"seats": "too_many_seats"})

        door = self.call("passes.pass.check", {"code": r["passes"][0]["code"]}, self.boss, self.club)
        self.assertTrue(door["admitted"])
        shown = self.manage("event.show", {"id": ev["id"]})["summary"]
        self.assertEqual((shown["seats"], shown["checked_in"]), (2, 1))

        other = self.person("Other")
        self.join(other, self.club)
        self.member("event.register", {"ticket": ev["tickets"][0]["id"]}, other)
        with self.assertRaises(Conflict) as full:
            self.manage("registration.add", {"ticket": ev["tickets"][0]["id"], "name": "Walk-in"})
        self.assertEqual(full.exception.code, "sold_out")

        left = self.member("registration.leave", {"id": r["id"]})
        self.assertEqual(left["status"], "cancelled")
        again = self.call("passes.pass.check", {"code": r["passes"][1]["code"]}, self.boss, self.club)
        self.assertEqual(again["outcome"], "revoked")

    def test_a_priced_seat_waits_for_its_payment_and_lapses_if_unpaid(self):
        ev = self.published(tickets=[{"name": "VIP", "price": "20000", "quantity": 1}])
        vip = ev["tickets"][0]["id"]
        r = self.member("event.register", {"ticket": vip, "account": "+255712345678"})
        self.assertEqual((r["status"], r["amount"], len(r["passes"])), ("confirmed", "20000.00", 1))

        self.till.answer = "sent"
        other = self.person("Other")
        self.join(other, self.club)
        self.manage("ticket.update", {"id": vip, "quantity": 2})
        wait = self.member("event.register", {"ticket": vip, "account": "+255700000000"}, other)
        self.assertEqual((wait["status"], wait["passes"]), ("pending", []))
        Job.objects.filter(operation="events.registration.expire").update(run_at=timezone.now())
        self.settle()
        self.assertEqual(m.Registration.objects.get(id=wait["id"]).status, "cancelled")
        with self.assertRaises(Conflict) as price:
            self.manage("ticket.update", {"id": vip, "price": "1000"})
        self.assertEqual(price.exception.code, "ticket_has_registrations")
        with self.assertRaises(Conflict):
            self.member("registration.leave", {"id": r["id"]})  # paid: ask the organiser

    def test_members_only_events_stay_hidden_and_drafts_never_show(self):
        ev = self.published()
        stranger = self.person("Stranger")
        with self.assertRaises(NotFound):
            self.member("place.show", {"id": ev["id"]}, stranger)
        self.assertEqual(self.member("place.list", {}, stranger)["items"], [])
        open_ = self.published(visibility="everyone")
        self.assertEqual([x["id"] for x in self.member("place.list", {}, stranger)["items"]], [open_["id"]])
        draft = self.manage("event.create", {"title": "Secret", "starts_at": soon(), "venue": "Hall",
                                             "tickets": [{"name": "Free"}]})
        with self.assertRaises(NotFound):
            self.member("event.register", {"ticket": draft["tickets"][0]["id"]})
        with self.assertRaises(Invalid) as where:
            self.manage("event.publish", {"id": self.manage("event.create", {"title": "Nowhere",
                                                                             "starts_at": soon()})["id"]})
        self.assertEqual(where.exception.fields, {"venue": "say_where"})

    def test_moving_or_calling_off_tells_seat_holders_and_reminders_follow_the_new_time(self):
        ev = self.published()
        r = self.member("event.register", {"ticket": ev["tickets"][0]["id"]})
        Notification.objects.all().delete()
        self.manage("event.update", {"id": ev["id"], "starts_at": soon(8), "ends_at": soon(8, 3)})
        self.assertTrue(Notification.objects.filter(recipient_id=self.fan.id, title__startswith="Changed").exists())
        reminders = Job.objects.filter(operation="events.event.remind")
        old = reminders.order_by("run_at").first()
        reminders.update(run_at=timezone.now())
        self.settle()
        told = Notification.objects.filter(recipient_id=self.fan.id, title__startswith="Tomorrow").count()
        self.assertEqual(told, 1)  # the reminder for the old time does nothing
        self.assertIsNotNone(old)

        gone = self.manage("event.cancel", {"id": ev["id"], "reason": "Venue flooded"})
        self.assertEqual((gone["status"], gone["cancelled_registrations"]), ("cancelled", 1))
        self.assertTrue(Notification.objects.filter(recipient_id=self.fan.id, title__startswith="Called off")
                        .exists())
        door = self.call("passes.pass.check", {"code": r["passes"][0]["code"]}, self.boss, self.club)
        self.assertEqual(door["outcome"], "revoked")

    def test_staff_add_guests_and_personal_data_is_exported(self):
        ev = self.published()
        guest = self.manage("registration.add", {"ticket": ev["tickets"][0]["id"], "name": "Speaker"})
        self.assertEqual((guest["status"], guest["name"], len(guest["passes"])), ("confirmed", "Speaker", 1))
        self.member("event.register", {"ticket": ev["tickets"][0]["id"]})
        listed = self.manage("registration.list", {"event": ev["id"]})["items"]
        self.assertEqual(len(listed), 2)
        from siliconie.events.application import personal

        self.assertEqual(len(personal.export(None, self.fan.id)["registrations"]), 1)
        with system_context(UUID(str(self.club["id"]))):
            self.assertEqual(personal.erase(None, self.fan.id), 1)
