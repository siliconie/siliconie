from datetime import date, timedelta

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.notifications.models import Notification

from support import SitelogsTestCase


class Layers(LayerTests):
    package = "siliconie.sitelogs"


class Attacks(AttackTests):
    packages = ["sitelogs"]


class Logging(SitelogsTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.firm = self.owner("Jenga")
        self.people = {}
        for name, role in (("Baraka", "site_manager"), ("Neema", "supervisor"), ("Juma", "site_manager")):
            p = self.person(name)
            self.join(p, self.firm)
            self.grant(p, role, self.firm)
            self.people[name] = p
        self.site = self.call("sitelogs.site.set", {"name": "Mikocheni flats", "code": "MK-01",
                                                    "manager": str(self.people["Baraka"].id)},
                              self.boss, self.firm)
        self.today = timezone.localdate(timezone=__import__("zoneinfo").ZoneInfo("Africa/Dar_es_Salaam"))

    def do(self, op, data, who="Baraka"):
        return self.call(f"sitelogs.{op}", data, self.people[who], self.firm)

    def day(self, **parts):
        return self.do("log.write", {"site": self.site["id"], **parts})

    def test_a_day_written_signed_and_countersigned(self):
        log = self.day(weather={"morning": "sunny", "afternoon": "rain", "rain_mm": "12.5", "temperature": 29},
                       workforce=[{"trade": "Masons", "count": 12}, {"trade": "labourers", "count": 20,
                                                                      "company": "Kazi Ltd"}],
                       equipment=[{"name": "Excavator", "hours": 6, "idle_hours": 2}])
        self.assertEqual(log["day"], self.today.isoformat())
        self.assertEqual(log["on_site"], 32)
        self.assertEqual(log["workforce"][0]["trade"], "masons")
        again = self.day(work=["Cast slab, grid A-C"], delays=[{"cause": "weather", "hours": 2}])
        self.assertEqual(again["id"], log["id"])  # one log a day, changed by parts
        self.assertEqual(again["on_site"], 32)
        signed = self.do("log.sign", {"id": log["id"]})
        self.assertEqual(signed["status"], "signed")
        with self.assertRaises(Conflict):
            self.day(notes="late change")
        self.assertEqual([x["id"] for x in self.do("waiting", {}, "Neema")["items"]], [log["id"]])
        done = self.do("log.countersign", {"id": log["id"]}, "Neema")
        self.assertEqual(done["status"], "countersigned")
        self.assertEqual(done["countersigned_by"], str(self.people["Neema"].id))
        with self.assertRaises(Conflict):
            self.day(notes="later still")
        remarked = self.do("log.remark", {"id": log["id"], "text": "Slab cured well"})
        self.assertEqual(remarked["remarks"][0]["text"], "Slab cured well")
        self.assertEqual(remarked["work"], ["Cast slab, grid A-C"])

    def test_the_signer_never_countersigns_and_a_returned_log_goes_back(self):
        log = self.day(work=["Blockwork level 2"])
        self.do("log.sign", {"id": log["id"]})
        with self.assertRaises(Forbidden):
            self.do("log.countersign", {"id": log["id"]})  # a site manager can't review at all
        self.grant(self.people["Neema"], "site_manager", self.firm)
        mine = self.call("sitelogs.log.write", {"site": self.site["id"], "day": (self.today - timedelta(days=1))
                                                .isoformat(), "work": ["Setting out"]}, self.people["Neema"],
                         self.firm)
        self.call("sitelogs.log.sign", {"id": mine["id"]}, self.people["Neema"], self.firm)
        with self.assertRaises(Conflict) as own:
            self.do("log.countersign", {"id": mine["id"]}, "Neema")
        self.assertEqual(own.exception.code, "countersign_someone_elses_log")
        back = self.do("log.send_back", {"id": log["id"], "reason": "Add the deliveries"}, "Neema")
        self.assertEqual((back["status"], back["returned"], back["signed_by"]), ("draft", "Add the deliveries", None))
        told = Notification.objects.filter(recipient_id=self.people["Baraka"].id, type="sitelogs.log").first()
        self.assertIn("sent back", told.title)
        fixed = self.day(deliveries=[{"item": "Cement", "quantity": "200 bags", "supplier": "Twiga"}])
        self.assertEqual(fixed["deliveries"][0]["item"], "Cement")
        self.assertEqual(self.do("log.sign", {"id": log["id"]})["status"], "signed")

    def test_what_a_log_refuses(self):
        with self.assertRaises(Invalid) as future:
            self.day(day=(self.today + timedelta(days=1)).isoformat(), work=["x"])
        self.assertEqual(future.exception.fields, {"day": "day_in_the_future"})
        for bad, field in (({"weather": {"morning": "snow"}}, "weather"),
                           ({"workforce": [{"trade": "masons", "count": -3}]}, "workforce"),
                           ({"workforce": [{"trade": "masons", "count": 2.5}]}, "workforce"),
                           ({"equipment": [{"name": "Crane", "hours": 30}]}, "equipment"),
                           ({"delays": [{"cause": "aliens", "hours": 1}]}, "delays"),
                           ({"photos": ["not-a-file"]}, "photos")):
            with self.assertRaises(Invalid) as no:
                self.day(**bad)
            self.assertIn(field, no.exception.fields)
        empty = self.day(notes="")
        with self.assertRaises(Conflict) as nothing:
            self.do("log.sign", {"id": empty["id"]})
        self.assertEqual(nothing.exception.code, "log_is_empty")
        with self.assertRaises(Conflict):
            self.do("log.remark", {"id": empty["id"], "text": "Too early"})
        self.call("sitelogs.site.set", {"id": self.site["id"], "active": False}, self.boss, self.firm)
        with self.assertRaises(Conflict) as closed:
            self.day(day=(self.today - timedelta(days=3)).isoformat(), work=["x"])
        self.assertEqual(closed.exception.code, "site_closed")

    def test_a_periods_summary(self):
        for back, crew, delay in ((2, 10, 3), (1, 14, 0), (0, 12, 1.5)):
            self.day(day=(self.today - timedelta(days=back)).isoformat(),
                     workforce=[{"trade": "masons", "count": crew}, {"trade": "steel fixers", "count": 4}],
                     equipment=[{"name": "Mixer", "hours": 5, "idle_hours": 1}],
                     delays=[{"cause": "materials", "hours": delay}] if delay else [],
                     weather={"morning": "rain", "rain_mm": 4})
        out = self.do("log.list", {"site": self.site["id"], "first": (self.today - timedelta(days=4)).isoformat()})
        s = out["summary"]
        self.assertEqual((s["days_logged"], len(s["missing"]), s["man_days_total"]), (3, 2, 48))
        self.assertEqual(s["man_days"], {"masons": 36, "steel fixers": 12})
        self.assertEqual((s["equipment_hours"], s["idle_hours"], s["rain_mm"]), (15.0, 3.0, 12.0))
        self.assertEqual(s["delay_hours"], {"materials": 4.5})
        self.assertEqual([x["day"] for x in out["items"]],
                         sorted((self.today - timedelta(days=b)).isoformat() for b in (0, 1, 2)))
        with self.assertRaises(Invalid):
            self.do("log.list", {"site": self.site["id"], "first": self.today.isoformat(),
                                 "last": (self.today - timedelta(days=2)).isoformat()})

    def test_sites_and_places_stay_apart(self):
        other, theirs = self.owner("Mjenzi")
        there = self.call("sitelogs.site.set", {"name": "Their site"}, other, theirs)
        with self.assertRaises(NotFound):
            self.do("log.write", {"site": there["id"], "work": ["sneak"]})
        log = self.day(work=["Mine"])
        with self.assertRaises(NotFound):
            self.call("sitelogs.log.show", {"id": log["id"]}, other, theirs)
        stranger = self.person("Stranger")
        with self.assertRaises(Invalid) as outsider:
            self.call("sitelogs.site.set", {"id": self.site["id"], "manager": str(stranger.id)}, self.boss,
                      self.firm)
        self.assertEqual(outsider.exception.fields, {"manager": "not_in_this_place"})
        with self.assertRaises(Forbidden):
            self.do("site.set", {"name": "Not allowed"})  # site managers don't set up sites
        names = [s["name"] for s in self.do("site.list", {}, "Neema")["items"]]
        self.assertEqual(names, ["Mikocheni flats"])
