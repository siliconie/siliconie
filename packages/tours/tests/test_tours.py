import json
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound
from siliconie.kernel.models import Job
from siliconie.kernel.pipeline import Credentials, Request, execute
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import ToursTestCase

DAR = ZoneInfo("Africa/Dar_es_Salaam")
POLICY = [{"days_before": 30, "refund_percent": 100}, {"days_before": 7, "refund_percent": 50}]


class Layers(LayerTests):
    package = "siliconie.tours"


class Attacks(AttackTests):
    packages = ["tours"]


class Touring(ToursTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.company = self.owner("Safari")
        self.asha = self.person("Asha")
        self.today = timezone.now().astimezone(DAR).date()
        self.tour = self.manage("tour.set", {
            "title": "Serengeti Migration", "adult_price": "1000", "child_price": "500", "duration_days": 4,
            "booking_mode": "instant", "deposit_percent": 30, "balance_due_days": 30, "cancellation": POLICY,
            "itinerary": [{"day": 1, "title": "Arusha to Serengeti"}, {"day": 4, "title": "Back to Arusha"}]})
        self.trip = self.manage("departure.set", {"tour": self.tour["id"], "seats": 10,
                                                  "starts_on": (self.today + timedelta(days=60)).isoformat()})

    def manage(self, op, data):
        return self.call(f"tours.{op}", data, self.boss, self.company)

    def traveller(self, op, data):
        return self.call(f"tours.{op}", data, self.asha, self.company, audience="member")

    def public(self, op, data):
        with self.captureOnCommitCallbacks(execute=True):
            out = execute(Request(operation=f"tours.public.{op}", input={"place": str(self.company["id"]), **data},
                                  container=self.root.id, audience="member",
                                  credentials=Credentials({}, "198.51.100.7")))
        return json.loads(json.dumps(out.data, cls=DjangoJSONEncoder))

    def staff_view(self, booking):
        return next(x for x in self.manage("booking.list", {})["items"] if x["id"] == booking["id"])

    def pay(self, invoice, amount):
        self.call("billing.payment.record", {"invoice": invoice, "method": "cash", "amount": amount}, self.boss,
                  self.company)

    def told(self, title):
        return Notification.objects.filter(recipient_id=self.asha.id, title=title).exists()

    def test_publishing_booking_paying_and_cancelling_by_the_policy(self):
        self.assertEqual(self.public("list", {})["items"], [])
        with self.assertRaises(NotFound):
            self.public("tour", {"slug": "serengeti-migration"})
        self.manage("tour.set", {"id": self.tour["id"], "status": "published"})
        shown = self.public("tour", {"slug": "serengeti-migration"})
        self.assertEqual([(d["seats_left"], d["ends_on"]) for d in shown["departures"]],
                         [(10, (self.today + timedelta(days=63)).isoformat())])

        b = self.traveller("book", {"departure": self.trip["id"], "adults": 2, "children": 1,
                                    "travellers": [{"name": "Asha", "age": 34}]})
        self.assertEqual((b["status"], b["total"], b["deposit"]), ("held", "2500.00", "750.00"))
        self.assertTrue(self.told(f"Serengeti Migration: pay the deposit to keep your places ({b['reference']})"))
        with self.assertRaises(Conflict) as err:
            self.traveller("book", {"departure": self.trip["id"], "adults": 8})
        self.assertEqual(err.exception.code, "not_enough_seats")
        staff = self.staff_view(b)
        self.pay(staff["deposit_invoice"], "750")
        self.assertEqual(self.staff_view(b)["status"], "confirmed")
        self.pay(staff["balance_invoice"], "1750")
        self.assertEqual(self.staff_view(b)["status"], "paid")
        self.assertEqual(self.manage("departure.travellers", {"id": self.trip["id"]})["items"][0]["paid"], "2500.00")

        gone = self.traveller("cancel", {"id": b["id"], "reason": "Change of plans"})
        self.assertEqual((gone["status"], gone["refunded"]), ("cancelled", "2500.00"))  # 60 days ahead: all back
        self.assertIn("give back 2500.00 by hand", gone["cancel_reason"])  # it was paid in cash
        self.assertEqual(self.public("tour", {"slug": "serengeti-migration"})["departures"][0]["seats_left"], 10)
        with self.assertRaises(Invalid):
            self.manage("tour.set", {"title": "Free", "status": "published"})

    def test_requests_held_deposits_and_calling_a_departure_off(self):
        self.manage("tour.set", {"id": self.tour["id"], "status": "published", "booking_mode": "request"})
        b = self.traveller("book", {"departure": self.trip["id"], "adults": 2})
        self.assertEqual(b["status"], "requested")
        declined = self.manage("booking.decline", {"id": b["id"], "note": "Fully booked by a group"})
        self.assertEqual(declined["status"], "declined")
        with self.assertRaises(Conflict):
            self.manage("booking.accept", {"id": b["id"]})

        late = self.traveller("book", {"departure": self.trip["id"], "adults": 1})
        self.assertEqual(self.manage("booking.accept", {"id": late["id"]})["status"], "held")
        from siliconie.tours.infrastructure.models import Booking

        Booking.objects.filter(id=late["id"]).update(hold_until=timezone.now() - timedelta(minutes=1))
        Job.objects.filter(operation="tours.booking.expire").update(run_at=timezone.now())
        self.settle()
        self.assertEqual(self.staff_view(late)["status"], "cancelled")

        kept = self.traveller("book", {"departure": self.trip["id"], "adults": 3})
        self.manage("booking.accept", {"id": kept["id"]})
        self.pay(self.staff_view(kept)["deposit_invoice"], "900")
        with self.assertRaises(Conflict):
            self.manage("departure.complete", {"id": self.trip["id"]})
        off = self.manage("departure.cancel", {"id": self.trip["id"], "reason": "Park closed by floods"})
        self.assertEqual(off["status"], "cancelled")
        self.assertEqual((self.staff_view(kept)["status"], self.staff_view(kept)["refunded"]), ("cancelled", "900.00"))
        self.assertTrue(self.told(f"Serengeti Migration on {self.today + timedelta(days=60)} is called off; "
                                  "what you paid is sent back"))
        self.assertEqual(Job.objects.filter(operation="tours.departure.remind").count(), 1)
        boss, other = self.owner("Other")
        with self.assertRaises(NotFound):
            self.call("tours.booking.cancel", {"id": kept["id"], "reason": "x"}, boss, other)
