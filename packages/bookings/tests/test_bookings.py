from contextlib import ExitStack
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from siliconie.bookings.infrastructure import models as m
from siliconie.kernel import Conflict, Invalid, NotFound, plugin, registry
from siliconie.kernel.models import Job
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification
from siliconie.payments.interface.providers import Provider, Started

from support import BookingsTestCase

DAR = ZoneInfo("Africa/Dar_es_Salaam")


@plugin("till")
class Till(Provider):
    label = "Till"
    methods = ("mobile_money",)

    def __init__(self):
        self.answer = "succeeded"

    def collect(self, ctx, charge):
        return Started(provider_ref=f"t-{str(charge.id)[:8]}", status=self.answer)


class Layers(LayerTests):
    package = "siliconie.bookings"


class Attacks(AttackTests):
    packages = ["bookings"]


class Base(BookingsTestCase):
    def setUp(self):
        super().setUp()
        self.till = Till()
        stack = ExitStack()
        stack.enter_context(registry.use("payments.provider", self.till))
        self.addCleanup(stack.close)
        self.boss, self.salon = self.owner("Boss")
        self.people = {}
        for name in ("Asha", "Baraka", "Chausiku"):
            self.people[name] = self.person(name)
            self.join(self.people[name], self.salon)
        self.day = (timezone.now().astimezone(DAR) + timedelta(days=3)).date()

    def manage(self, op, data):
        return self.call(f"bookings.{op}", data, self.boss, self.salon)

    def member(self, op, data, name="Asha"):
        return self.call(f"bookings.{op}", data, self.people[name], self.salon, audience="member")

    def at(self, hour, minute=0, day=None):
        return datetime.combine(day or self.day, time(hour, minute), DAR).isoformat()

    def resource(self, name="Neema"):
        return self.manage("resource.set", {"name": name, "kind": "person", "hours": [
            {"day": d, "start": "09:00", "end": "17:00"} for d in range(7)]})

    def service(self, resources, **extra):
        return self.manage("service.set", {"name": "Haircut", "minutes": 60,
                                           "resources": [r["id"] for r in resources], **extra})

    def told(self, name, title):
        return Notification.objects.filter(recipient_id=self.people[name].id, title=title).exists()


class Booking(Base):
    def test_open_slots_and_one_booking_per_slot(self):
        s = self.service([self.resource()])
        found = self.member("slots.find", {"service": s["id"], "since": self.day.isoformat()})["items"]
        self.assertEqual(len(found), 15)  # 09:00 to 16:00, every half hour
        self.assertEqual(found[0]["local"], f"{self.day} 09:00")
        b = self.member("book", {"service": s["id"], "starts_at": self.at(10)})
        self.assertEqual((b["status"], b["local"]), ("confirmed", f"{self.day} 10:00"))
        self.assertTrue(self.told("Asha", f"Booked: Haircut on {self.day} 10:00"))
        left = self.member("slots.find", {"service": s["id"], "since": self.day.isoformat()}, "Baraka")["items"]
        self.assertEqual(len(left), 12)
        for at in (self.at(10), self.at(10, 30)):
            with self.assertRaises(Conflict) as err:
                self.member("book", {"service": s["id"], "starts_at": at}, "Baraka")
            self.assertEqual(err.exception.code, "slot_taken")
        self.assertEqual(self.member("book", {"service": s["id"], "starts_at": self.at(11)}, "Baraka")["status"],
                         "confirmed")
        with self.assertRaises(Conflict) as err:
            self.member("book", {"service": s["id"], "starts_at": self.at(18)}, "Baraka")  # after hours
        self.assertEqual(err.exception.code, "slot_taken")
        soon = timezone.now() + timedelta(minutes=10)
        with self.assertRaises(Conflict) as err:
            self.member("book", {"service": s["id"], "starts_at": soon.isoformat()}, "Chausiku")
        self.assertEqual(err.exception.code, "too_soon_to_book")
        self.assertEqual([x["id"] for x in self.member("mine", {})["items"]], [b["id"]])

    def test_capacity_buffer_time_away_and_a_second_resource(self):
        neema = self.resource()
        s = self.service([neema], capacity=2, buffer_minutes=15)
        self.member("book", {"service": s["id"], "starts_at": self.at(10)})
        self.member("book", {"service": s["id"], "starts_at": self.at(10)}, "Baraka")
        with self.assertRaises(Conflict):
            self.member("book", {"service": s["id"], "starts_at": self.at(10)}, "Chausiku")
        with self.assertRaises(Conflict):  # 11:00 falls in the 15 minutes kept free after 10:00
            self.member("book", {"service": s["id"], "starts_at": self.at(11)}, "Chausiku")
        self.member("book", {"service": s["id"], "starts_at": self.at(11, 30)}, "Chausiku")
        self.manage("block.add", {"resource": neema["id"], "starts_at": self.at(13), "ends_at": self.at(15),
                                  "reason": "Training"})
        with self.assertRaises(Conflict):
            self.member("book", {"service": s["id"], "starts_at": self.at(13, 30)}, "Chausiku")
        juma = self.resource("Juma")
        self.manage("service.set", {"id": s["id"], "resources": [neema["id"], juma["id"]]})
        b = self.member("book", {"service": s["id"], "starts_at": self.at(13, 30)}, "Chausiku")
        self.assertEqual(b["resource_name"], "Juma")
        with self.assertRaises(Invalid):
            self.manage("resource.set", {"name": "Bad", "hours": [{"day": 0, "start": "17:00", "end": "09:00"}]})
        with self.assertRaises(Invalid):
            self.manage("service.set", {"name": "Odd", "price": "1000", "deposit": "5000"})

    def test_approval_deposits_and_cancelling(self):
        s = self.service([self.resource()], needs_approval=True, price="20000", deposit="5000")
        b = self.member("book", {"service": s["id"], "starts_at": self.at(10), "account": "+255712345678"})
        self.assertEqual((b["status"], b["paid"], b["amount"]), ("requested", True, "5000.00"))
        self.assertEqual(self.manage("booking.approve", {"id": b["id"]})["status"], "confirmed")
        other = self.member("book", {"service": s["id"], "starts_at": self.at(12), "account": "+255700000000"},
                            "Baraka")
        self.assertEqual(self.manage("booking.decline", {"id": other["id"], "note": "Closed"})["status"],
                         "declined")
        self.assertTrue(self.told("Baraka", f"Your booking for Haircut on {self.day} 12:00 was declined"))
        self.assertEqual(self.member("cancel", {"id": b["id"]})["status"], "cancelled")
        self.assertFalse(self.told("Asha", f"Your booking for Haircut on {self.day} 10:00 was cancelled"))
        self.till.answer = "sent"
        held = self.member("book", {"service": s["id"], "starts_at": self.at(14), "account": "+255700000001"},
                           "Chausiku")
        self.assertEqual(held["status"], "held")
        with self.assertRaises(Conflict):  # the slot is held while the deposit comes through
            self.member("book", {"service": s["id"], "starts_at": self.at(14), "account": "+255700000002"})
        Job.objects.filter(operation="bookings.booking.expire").update(run_at=timezone.now())
        self.settle()
        self.assertEqual(m.Booking.objects.get(id=held["id"]).status, "cancelled")

    def test_the_diary_moving_reminders_and_no_shows(self):
        s = self.service([self.resource()])
        yesterday = self.day - timedelta(days=4)
        walk_in = self.manage("booking.make", {"service": s["id"], "starts_at": self.at(10, day=yesterday),
                                               "name": "Walk-in", "phone": "0712000000"})
        self.assertEqual(self.manage("booking.done", {"id": walk_in["id"]})["status"], "done")
        late = self.manage("booking.make", {"service": s["id"], "starts_at": self.at(11, day=yesterday),
                                            "person": str(self.people["Baraka"].id)})
        self.assertEqual(self.manage("booking.no_show", {"id": late["id"]})["status"], "no_show")
        b = self.member("book", {"service": s["id"], "starts_at": self.at(10)})
        with self.assertRaises(Conflict) as err:
            self.manage("booking.done", {"id": b["id"]})
        self.assertEqual(err.exception.code, "booking_not_started")
        moved = self.member("move", {"id": b["id"], "starts_at": self.at(12)})
        self.assertEqual(moved["local"], f"{self.day} 12:00")
        Job.objects.filter(operation="bookings.booking.remind").update(run_at=timezone.now())
        self.settle()
        self.assertEqual(Notification.objects.filter(recipient_id=self.people["Asha"].id,
                                                     title__startswith="Reminder: ").count(), 1)
        self.assertTrue(self.told("Asha", f"Reminder: Haircut on {self.day} 12:00"))
        self.manage("service.set", {"id": s["id"], "cancel_hours": 720})
        with self.assertRaises(Conflict) as err:
            self.member("move", {"id": b["id"], "starts_at": self.at(14)})
        self.assertEqual(err.exception.code, "too_late_to_move")
        self.manage("booking.cancel", {"id": b["id"]})
        self.assertTrue(self.told("Asha", f"Your booking for Haircut on {self.day} 12:00 was cancelled"))
        diary = self.manage("booking.list", {"since": self.at(0, day=yesterday)})["items"]
        self.assertEqual([x["status"] for x in diary], ["done", "no_show", "cancelled"])

    def test_who_may_book_and_other_places(self):
        s = self.service([self.resource()])
        stranger = self.person("Stranger")
        self.assertEqual(self.call("bookings.services", {}, stranger, self.salon, audience="member")["items"], [])
        with self.assertRaises(NotFound):
            self.call("bookings.book", {"service": s["id"], "starts_at": self.at(10)}, stranger, self.salon,
                      audience="member")
        self.manage("service.set", {"id": s["id"], "open_to": "anyone"})
        self.assertEqual(self.call("bookings.book", {"service": s["id"], "starts_at": self.at(10)}, stranger,
                                   self.salon, audience="member")["status"], "confirmed")
        b = self.member("book", {"service": s["id"], "starts_at": self.at(12)})
        with self.assertRaises(NotFound):
            self.member("cancel", {"id": b["id"]}, "Baraka")
        boss, other = self.owner("Other boss")
        with self.assertRaises(NotFound):
            self.call("bookings.booking.show", {"id": b["id"]}, boss, other)
        self.manage("service.set", {"id": s["id"], "status": "archived"})
        with self.assertRaises(NotFound):
            self.member("slots.find", {"service": s["id"], "since": self.day.isoformat()})
