from datetime import timedelta

from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, new_id
from siliconie.kernel.models import OutboxEvent
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.passes.interface import api
from siliconie.passes.infrastructure import models as m

from support import PassesTestCase


class Layers(LayerTests):
    package = "siliconie.passes"


class Attacks(AttackTests):
    packages = ["passes"]


class PassTests(PassesTestCase):
    def setUp(self):
        super().setUp()
        self.boss, self.club = self.owner("Boss")
        self.guest = self.person("Guest")
        self.join(self.guest, self.club)

    def manage(self, op, data=None, by=None):
        return self.call(f"passes.{op}", data, by or self.boss, self.club)

    def test_a_pass_lets_its_holder_in_once_and_the_door_log_keeps_every_try(self):
        p = self.manage("pass.issue", {"person": self.guest.id, "label": "Gala dinner"})
        self.assertRegex(p["code"], r"^[2-9A-HJKMNP-Z]{4}-[2-9A-HJKMNP-Z]{4}-[2-9A-HJKMNP-Z]{4}$")
        self.assertEqual((p["holder"], p["status"]), ("Guest", "active"))

        peek = self.manage("pass.check", {"code": p["code"], "admit": False})
        self.assertEqual((peek["outcome"], peek["scan"]), ("admitted", None))
        self.assertEqual(m.Scan.objects.count(), 0)

        typed = p["code"].replace("-", "").lower()
        first = self.manage("pass.check", {"code": typed, "gate": "Main"})
        self.assertEqual((first["admitted"], first["pass"]["holder"], first["uses_left"]), (True, "Guest", 0))
        self.assertIsNone(first["pass"]["code"])  # the door already has it
        again = self.manage("pass.check", {"code": p["code"]})
        self.assertEqual(again["outcome"], "already_used")
        nobody = self.manage("pass.check", {"code": "AAAA-BBBB-CCCC"})
        self.assertEqual((nobody["outcome"], "pass" in nobody), ("unknown", False))

        log = self.manage("scan.list")["items"]
        self.assertEqual([s["outcome"] for s in log], ["unknown", "already_used", "admitted"])
        shown = self.manage("pass.show", {"id": p["id"]})
        self.assertEqual(len(shown["scans"]), 2)

        back = self.manage("pass.undo", {"scan": first["scan"]})
        self.assertEqual((back["status"], back["uses"]), ("active", 0))
        with self.assertRaises(Conflict):
            self.manage("pass.undo", {"scan": first["scan"]})

    def test_windows_gates_uses_and_revoking_decide_the_door(self):
        later = self.manage("pass.issue", {"holder_name": "Walk-in",
                                           "valid_from": (timezone.now() + timedelta(days=1)).isoformat()})
        self.assertEqual(self.manage("pass.check", {"code": later["code"]})["outcome"], "too_early")
        old = self.manage("pass.issue", {"holder_name": "Late",
                                         "valid_until": (timezone.now() - timedelta(minutes=1)).isoformat()})
        self.assertEqual(self.manage("pass.check", {"code": old["code"]})["outcome"], "expired")
        vip = self.manage("pass.issue", {"holder_name": "VIP", "gates": ["VIP"], "uses_allowed": 2})
        self.assertEqual(self.manage("pass.check", {"code": vip["code"], "gate": "Main"})["outcome"], "wrong_gate")
        self.assertEqual(self.manage("pass.check", {"code": vip["code"], "gate": "VIP"})["uses_left"], 1)
        self.assertEqual(self.manage("pass.check", {"code": vip["code"], "gate": "VIP"})["uses_left"], 0)

        card = self.manage("pass.issue", {"holder_name": "Member", "uses_allowed": 10})
        gone = self.manage("pass.revoke", {"id": card["id"], "reason": "Lost card"})
        door = self.manage("pass.check", {"code": card["code"]})
        self.assertEqual((door["outcome"], door["pass"]["reason"]), ("revoked", "Lost card"))
        self.assertEqual(gone["status"], "revoked")
        self.assertEqual(self.manage("pass.restore", {"id": card["id"]})["status"], "active")

        with self.assertRaises(Invalid) as who:
            self.manage("pass.issue", {})
        self.assertEqual(who.exception.fields, {"holder_name": "say_who_holds_it"})
        with self.assertRaises(Invalid):
            self.manage("pass.issue", {"holder_name": "X", "uses_allowed": 0})

    def test_door_staff_only_check_and_a_place_never_opens_another_places_pass(self):
        door = self.person("Door")
        self.join(door, self.club)
        self.grant(door, "door", self.club)
        p = self.manage("pass.issue", {"holder_name": "Fan"})
        self.assertTrue(self.manage("pass.check", {"code": p["code"]}, by=door)["admitted"])
        with self.assertRaises(Forbidden):
            self.manage("pass.issue", {"holder_name": "Friend"}, by=door)
        with self.assertRaises(Forbidden):
            self.manage("pass.list", by=door)

        other_boss, other = self.owner("Other")
        theirs = self.call("passes.pass.issue", {"holder_name": "Fan"}, other_boss, other)
        self.assertEqual(self.manage("pass.check", {"code": theirs["code"]})["outcome"], "unknown")
        with self.assertRaises(NotFound):
            self.manage("pass.show", {"id": theirs["id"]})

    def test_holders_see_their_own_passes_and_packages_issue_and_hear_of_admissions(self):
        thing = new_id()
        with system_context(self.club["id"]) as ctx:
            made = api.issue(ctx, "events.ticket", thing, person=self.guest.id, label="Day 1")
            api.issue(ctx, "events.ticket", thing, holder_name="Plus one")
        mine = self.call("passes.mine.list", {}, self.guest, self.club, audience="member")["items"]
        self.assertEqual([x["code"] for x in mine], [made["code"]])
        with self.assertRaises(NotFound):
            self.call("passes.mine.show", {"id": api.of_subject("events.ticket", thing)[1]["id"]}, self.guest,
                      self.club, audience="member")

        self.manage("pass.check", {"code": made["code"]})
        told = OutboxEvent.objects.filter(name="passes.admitted").get()
        self.assertEqual((told.payload["subject_kind"], told.payload["person"]), ("events.ticket", str(self.guest.id)))
        self.assertEqual(api.counts(self.club["id"], "events.ticket", thing), {"used": 1, "active": 1})
        with system_context(self.club["id"]) as ctx:
            self.assertEqual(api.revoke_all(ctx, "events.ticket", thing, "Called off"), 2)
        self.assertEqual(api.counts(self.club["id"], "events.ticket", thing), {"revoked": 2})

        from siliconie.passes.application import personal

        self.assertEqual(len(personal.export(None, self.guest.id)["passes"]), 1)
        self.assertEqual(personal.erase(None, self.guest.id), 1)

