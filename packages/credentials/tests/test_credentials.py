from datetime import date, datetime, timezone
from uuid import uuid4

from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import Job
from siliconie.kernel.personal import personal_data
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.credentials.application.ports import today
from siliconie.credentials.application.records import REMIND
from siliconie.credentials.domain import entities as e
from siliconie.credentials.domain import rules
from siliconie.credentials.infrastructure.models import Record
from siliconie.credentials.interface import api as credentials
from siliconie.notifications.models import Notification
from siliconie.storage.models import File

from support import CredentialsTestCase

BID = "tender.bid"


class Layers(LayerTests):
    package = "siliconie.credentials"


class Attacks(AttackTests):
    packages = ["credentials"]


class Rules(SimpleTestCase):
    def record(self, **extra):
        return e.Record(id=uuid4(), container_id=uuid4(), title="Licence", **extra)

    def test_it_holds_through_its_last_day(self):
        r = self.record(starts_on=date(2026, 1, 1), expires_on=date(2026, 12, 31))
        for on, state in [(date(2025, 12, 31), "not_started"), (date(2026, 1, 1), "valid"),
                          (date(2026, 12, 31), "valid"), (date(2027, 1, 1), "expired")]:
            with self.subTest(on):
                self.assertEqual(r.state(on), state)
        self.assertEqual(self.record().state(date(2099, 1, 1)), "valid")

    def test_the_best_record_for_the_day_is_found(self):
        kind, here, above, far = e.Kind(id=uuid4(), container_id=uuid4(), title="CRB"), uuid4(), uuid4(), uuid4()
        old = self.record(kind_id=kind.id, expires_on=date(2026, 12, 31))
        new = self.record(kind_id=kind.id, starts_on=date(2027, 1, 1), expires_on=date(2027, 12, 31))

        def check(r, place, passed):
            return e.Check(id=uuid4(), record_id=r.id, container_id=place, person_id=uuid4(), passed=passed)

        def best(on, checks=(), records=(old, new)):
            row = rules.standing([kind], records, checks, (above, here), on)[0]
            return row["record"], row["state"], row["check"].passed if row["check"] else None

        self.assertEqual(best(date(2026, 6, 1)), (old, "valid", None))
        self.assertEqual(best(date(2027, 6, 1)), (new, "valid", None))
        self.assertEqual(best(date(2028, 6, 1)), (new, "expired", None))
        self.assertEqual(best(date(2026, 6, 1), records=()), (None, "missing", None))
        day = date(2026, 6, 1)
        self.assertEqual(best(day, [check(old, far, True)])[2], None)  # another place's finding says nothing here
        self.assertEqual(best(day, [check(old, here, False), check(old, above, True)])[2], False)  # the nearest
        self.assertEqual(best(day, [check(old, here, False), check(old, here, True)])[2], True)  # the latest
        twin = self.record(kind_id=kind.id, expires_on=date(2026, 7, 1))
        self.assertEqual(best(day, [check(twin, here, True)], (old, twin)), (twin, "valid", True))


class Credentials(CredentialsTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.person("Admin")
        self.grant(self.admin, "owner")
        self.boss, self.firm = self.owner("Boss")
        self.buyer, self.office = self.owner("Buyer")
        self.kind = self.call("credentials.kind.create", {"title": "Business licence"}, self.admin)["id"]

    def add(self, by=None, place=None, **given):
        given = {"kind": self.kind, "expires_on": self.day(100), "number": "BL-1", **given}
        return self.call("credentials.record.add", given, by or self.boss, place or self.firm)

    def refused(self, code, operation, data, by, place=None, error=Conflict, audience="manage"):
        with self.assertRaises(error) as caught:
            self.call(operation, data, by, place, audience)
        self.assertEqual(caught.exception.code, code)

    def wrong(self, fields, operation, data, by=None, place=None, audience="manage"):
        with self.assertRaises(Invalid) as caught:
            self.call(operation, data, by or self.boss, place or self.firm, audience)
        self.assertEqual(caught.exception.fields, fields)

    def told(self, person):
        return list(Notification.objects.filter(recipient_id=person.id, type__startswith="credentials.")
                    .order_by("id").values_list("title", flat=True))

    # -- kinds ------------------------------------------------------------------------------------------------------
    def test_kinds_reach_the_places_inside_and_are_changed_where_they_are_kept(self):
        made = self.call("credentials.kind.create", {"title": "Induction", "about": "person", "needs_expiry": False},
                         self.boss, self.firm)
        self.assertEqual([k["title"] for k in self.call("credentials.kind.list", {}, self.boss, self.firm)["items"]],
                         ["Business licence", "Induction"])
        self.assertEqual(len(self.call("credentials.kind.list", {}, self.buyer, self.office)["items"]), 1)
        self.refused("credential_kind_kept_above", "credentials.kind.update", {"id": self.kind, "title": "X"},
                     self.boss, self.firm)
        self.refused("no_such_credential_kind", "credentials.record.add", {"kind": made["id"]}, self.buyer,
                     self.office, error=NotFound)
        self.wrong({"kind": "credential_kind_not_for_this"}, "credentials.record.add", {"kind": made["id"]})
        self.call("credentials.kind.update", {"id": self.kind, "retired": True}, self.admin)
        self.wrong({"kind": "credential_kind_retired"}, "credentials.record.add",
                   {"kind": self.kind, "expires_on": self.day(5)})
        for days in ([0], [366], [True], list(range(1, 9))):
            with self.subTest(days):
                with self.assertRaises(Invalid):
                    self.call("credentials.kind.create", {"title": "X", "remind_days": days}, self.boss, self.firm)

    def test_a_kind_says_what_a_record_needs(self):
        strict = self.call("credentials.kind.create", {"title": "Tax clearance", "needs_number": True,
                                                       "needs_file": True}, self.boss, self.firm)["id"]
        whole = {"kind": strict, "expires_on": self.day(9), "number": "T-1", "file": self.file(self.boss, self.firm)}
        for field in ("expires_on", "number", "file"):
            with self.subTest(field):
                self.wrong({field: "required"}, "credentials.record.add",
                           {k: v for k, v in whole.items() if k != field})
        made = self.call("credentials.record.add", whole, self.boss, self.firm)
        self.assertEqual((made["title"], made["has_file"], made["state"]), ("Tax clearance", True, "valid"))
        self.wrong({"file": "credential_file_unknown"}, "credentials.record.add", whole)  # a file is used once
        self.wrong({"title": "required"}, "credentials.record.add", {"number": "1"})
        self.wrong({"expires_on": "credential_ends_before_start"}, "credentials.record.add",
                   {"title": "A", "starts_on": self.day(5), "expires_on": self.day(4)})
        self.wrong({"starts_on": "invalid_date"}, "credentials.record.add", {"title": "A", "starts_on": "soon"})

    def test_a_scan_is_uploaded_and_opened_by_those_who_may_see_it(self):
        scan = {"name": "scan.pdf", "content_type": "application/pdf", "size": 9}
        started = self.call("credentials.file.start", scan, self.boss, self.firm)
        self.assertTrue(started["upload"]["url"])
        made = self.add(file=started["file"]["id"])  # the store says the bytes have arrived
        self.assertEqual((made["file"]["name"], bool(made["file"]["url"])), ("scan.pdf", True))
        # an edit that gives the file back as it was shown keeps it
        kept = self.call("credentials.record.update", {"id": made["id"], "note": "Early",
                                                        "file": made["file"]["id"]},
                         self.boss, self.firm)
        self.assertEqual(kept["file"]["id"], started["file"]["id"])
        self.call("credentials.record.share", {"id": made["id"], "to": self.office["id"]}, self.boss, self.firm)
        seen = self.call("credentials.shared.show", {"id": made["id"]}, self.buyer, self.office)
        self.assertTrue(seen["file"]["url"])
        with self.assertRaises(Invalid):
            self.call("credentials.file.start", {**scan, "content_type": "text/html"}, self.boss, self.firm)
        own = self.mine("upload", scan, self.buyer, self.office)["file"]
        self.assertEqual(own["container"], str(self.root.id))

    def test_the_platform_s_check_counts_everywhere(self):
        made = self.add()
        for place in (self.office["id"], str(self.root.id)):
            self.call("credentials.record.share", {"id": made["id"], "to": place}, self.boss, self.firm)
        self.call("credentials.check.add", {"id": made["id"], "passed": True}, self.admin)
        self.assertTrue(self.call("credentials.shared.show", {"id": made["id"]}, self.buyer,
                                  self.office)["check"]["passed"])

    def test_only_a_file_the_caller_uploaded_for_this_is_taken(self):
        for file in (self.file(self.buyer, self.firm), self.file(self.boss, self.office),
                     self.file(self.boss, self.firm, purpose="form.answer"), "nonsense", str(uuid4())):
            with self.subTest(file):
                self.wrong({"file": "credential_file_unknown"}, "credentials.record.add", {"title": "A", "file": file})

    # -- records ----------------------------------------------------------------------------------------------------
    def test_a_record_changes_until_somebody_else_has_seen_it(self):
        first, second = self.file(self.boss, self.firm), self.file(self.boss, self.firm)
        made = self.add(file=first)
        out = self.call("credentials.record.update", {"id": made["id"], "number": "BL-2", "file": second}, self.boss,
                        self.firm)
        self.assertEqual((out["number"], out["expires_on"], out["fixed"]), ("BL-2", made["expires_on"], False))
        self.assertFalse(File.objects.filter(id=first).exclude(status="deleted").exists())
        out = self.call("credentials.record.share", {"id": made["id"], "to": self.office["id"]}, self.boss, self.firm)
        self.assertEqual((out["fixed"], out["shares"][0]["place_name"]), (True, "Buyer Co"))
        self.refused("credential_fixed", "credentials.record.update", {"id": made["id"], "number": "BL-3"}, self.boss,
                     self.firm)
        self.refused("credential_fixed", "credentials.record.remove", {"id": made["id"]}, self.boss, self.firm)
        out = self.call("credentials.record.update", {"id": made["id"], "note": "In the safe"}, self.boss, self.firm)
        self.assertEqual(out["note"], "In the safe")
        self.call("credentials.record.unshare", {"id": made["id"], "to": self.office["id"]}, self.boss, self.firm)
        self.refused("credential_fixed", "credentials.record.remove", {"id": made["id"]}, self.boss, self.firm)
        out = self.call("credentials.record.withdraw", {"id": made["id"], "reason": "Revoked"}, self.boss, self.firm)
        self.assertEqual((out["state"], out["reason"]), ("withdrawn", "Revoked"))

    def test_one_nobody_saw_can_be_deleted_with_its_file(self):
        file = self.file(self.boss, self.firm)
        made = self.add(file=file)
        self.call("credentials.record.remove", {"id": made["id"]}, self.boss, self.firm)
        self.assertFalse(Record.objects.exists())
        self.assertFalse(File.objects.filter(id=file).exclude(status="deleted").exists())

    def test_a_renewal_keeps_both_and_is_made_once(self):
        old = self.add(issuer="City council", expires_on=self.day(10))
        new = self.call("credentials.record.replace", {"id": old["id"], "starts_on": self.day(11),
                                                       "expires_on": self.day(376)}, self.boss, self.firm)
        self.assertEqual((new["issuer"], new["kind"], new["replaces"], new["number"]),
                         ("City council", self.kind, old["id"], ""))
        self.refused("credential_replaced", "credentials.record.replace",
                     {"id": old["id"], "expires_on": self.day(9)}, self.boss, self.firm)

        def held(days):
            out = self.call("credentials.standing.show", {"kinds": [self.kind], "on": self.day(days)}, self.boss,
                            self.firm)["items"][0]
            return out["record"], out["state"]

        self.assertEqual((held(10), held(11)), ((old["id"], "valid"), (new["id"], "valid")))
        self.assertEqual(held(400), (new["id"], "expired"))
        soon = self.call("credentials.record.list", {"until": self.day(30)}, self.boss, self.firm)["items"]
        self.assertEqual([r["id"] for r in soon], [old["id"]])

    def test_a_place_keeps_its_members_and_no_one_else_s(self):
        driver = self.person("Driver")
        self.wrong({"person": "credential_not_a_member"}, "credentials.record.add",
                   {"title": "Driving licence", "person": str(driver.id)})
        self.join(driver, self.firm)
        made = self.call("credentials.record.add", {"title": "Driving licence", "person": str(driver.id)}, self.boss,
                         self.firm)
        self.assertEqual(made["person"]["name"], "Driver")
        with self.assertRaises(Forbidden):
            self.call("credentials.record.list", {}, driver, self.firm)
        self.assertEqual(self.mine("list", {}, driver)["items"], [])
        self.refused("no_such_credential", "credentials.record.show", {"id": made["id"]}, self.buyer, self.office,
                     error=NotFound)

    # -- one's own --------------------------------------------------------------------------------------------------
    def test_a_person_s_own_are_theirs_everywhere_and_hidden_from_staff(self):
        asha = self.person("Asha")
        self.assertEqual([k["id"] for k in self.mine("kinds", {}, asha)["items"]], [self.kind])
        made = self.mine("add", {"kind": self.kind, "expires_on": self.day(50), "file": self.file(asha)}, asha)
        self.join(asha, self.firm)
        self.assertEqual(self.mine("show", {"id": made["id"]}, asha, self.firm)["id"], made["id"])
        self.refused("no_such_credential", "credentials.mine.show", {"id": made["id"]}, self.boss, error=NotFound,
                     audience="member")
        self.assertEqual(self.call("credentials.record.list", {}, self.admin)["items"], [])  # kept at the root
        self.refused("no_such_credential", "credentials.record.show", {"id": made["id"]}, self.admin, error=NotFound)
        self.refused("no_such_credential", "credentials.check.add", {"id": made["id"], "passed": True}, self.admin,
                     error=NotFound)
        self.mine("share", {"id": made["id"], "to": str(self.root.id)}, asha)
        self.call("credentials.check.add", {"id": made["id"], "passed": True}, self.admin)
        self.assertEqual(self.mine("show", {"id": made["id"]}, asha)["checks"][0]["passed"], True)

    # -- sharing and checking ---------------------------------------------------------------------------------------
    def test_a_shared_one_is_seen_without_the_holder_s_notes_until_it_ends(self):
        made = self.add(note="Paid late")
        self.refused("no_such_credential", "credentials.shared.show", {"id": made["id"]}, self.buyer, self.office,
                     error=NotFound)
        for _ in range(2):  # the second time changes nothing
            out = self.call("credentials.record.share", {"id": made["id"], "to": self.office["id"]}, self.boss,
                            self.firm)
        self.assertEqual(len(out["shares"]), 1)
        self.assertEqual([r["id"] for r in self.call("credentials.shared.list", {}, self.buyer,
                                                     self.office)["items"]], [made["id"]])
        seen = self.call("credentials.shared.show", {"id": made["id"]}, self.buyer, self.office)
        self.assertEqual((seen["holder"]["name"], seen["number"], seen["check"]), ("Boss Co", "BL-1", None))
        self.assertFalse({"note", "keeper", "shares", "checks"} & set(seen))
        self.call("credentials.record.unshare", {"id": made["id"], "to": self.office["id"]}, self.boss, self.firm)
        self.refused("no_such_credential", "credentials.shared.show", {"id": made["id"]}, self.buyer, self.office,
                     error=NotFound)
        self.wrong({"to": "credential_kept_there"}, "credentials.record.share",
                   {"id": made["id"], "to": self.firm["id"]})
        self.refused("no_such_place", "credentials.record.share", {"id": made["id"], "to": str(uuid4())}, self.boss,
                     self.firm, error=NotFound)

    def test_a_check_is_seen_by_the_holder_and_the_place_that_made_it(self):
        made, (other, shop) = self.add(), self.owner("Other")
        for place in (self.office, shop):
            self.call("credentials.record.share", {"id": made["id"], "to": place["id"]}, self.boss, self.firm)
        self.wrong({"note": "required"}, "credentials.check.add", {"id": made["id"], "passed": False}, self.buyer,
                   self.office)
        self.call("credentials.check.add", {"id": made["id"], "passed": False, "note": "Wrong name"}, self.buyer,
                  self.office)
        self.assertEqual(self.told(self.boss), ["Buyer Co did not accept: Business licence"])
        self.assertIsNone(self.call("credentials.shared.show", {"id": made["id"]}, other, shop)["check"])
        self.call("credentials.check.add", {"id": made["id"], "passed": True}, self.buyer, self.office)
        self.assertTrue(self.call("credentials.shared.show", {"id": made["id"]}, self.buyer,
                                  self.office)["check"]["passed"])
        shown = self.call("credentials.record.show", {"id": made["id"]}, self.boss, self.firm)["checks"]
        self.assertEqual([(c["place_name"], c["passed"]) for c in shown], [("Buyer Co", True)])

    def test_nobody_checks_their_own(self):
        made = self.add()
        self.refused("credential_own", "credentials.check.add", {"id": made["id"], "passed": True}, self.boss,
                     self.firm)
        helper, driver = self.person("Helper"), self.person("Driver")
        for p in (helper, driver):
            self.join(p, self.firm)
            self.grant(p, "manager", self.firm)
        self.refused("credential_own", "credentials.check.add", {"id": made["id"], "passed": True}, helper, self.firm)
        # Someone who works for both places.
        self.call("credentials.record.share", {"id": made["id"], "to": self.office["id"]}, self.boss, self.firm)
        self.join(helper, self.office)
        self.grant(helper, "manager", self.office)
        self.refused("credential_own", "credentials.check.add", {"id": made["id"], "passed": True}, helper,
                     self.office)
        # A member's, kept by the place: not the member, not who recorded it, but a third person may.
        about = self.add(person=str(driver.id))
        for p in (self.boss, driver):
            self.refused("credential_own", "credentials.check.add", {"id": about["id"], "passed": True}, p, self.firm)
        self.call("credentials.check.add", {"id": about["id"], "passed": True}, helper, self.firm)

    # -- reminders --------------------------------------------------------------------------------------------------
    def test_people_are_reminded_before_and_after_it_expires(self):
        made = self.add(expires_on=self.day(45))
        self.assertEqual(Job.objects.filter(operation=REMIND).count(), 3)  # 30 and 7 days before, and after
        self.run_reminders(made["id"])
        self.assertEqual(sorted(self.told(self.boss)), ["Expired: Business licence"] +
                         ["Renew soon: Business licence"] * 2)

    def test_no_reminder_for_one_that_was_changed_replaced_or_withdrawn(self):
        moved, renewed, gone = (self.add(expires_on=self.day(n)) for n in (20, 21, 22))
        self.call("credentials.record.update", {"id": moved["id"], "expires_on": self.day(5)}, self.boss, self.firm)
        self.call("credentials.record.replace", {"id": renewed["id"], "expires_on": self.day(400)}, self.boss,
                  self.firm)
        self.call("credentials.record.withdraw", {"id": gone["id"], "reason": "Closed"}, self.boss, self.firm)
        for r in (moved, renewed, gone):
            self.run_reminders(r["id"])
        self.assertEqual(self.told(self.boss), ["Expired: Business licence"])  # only the new day of the first

    def test_others_are_reminded_when_the_keeper_left_and_the_member_too(self):
        helper, driver = self.person("Helper"), self.person("Driver")
        for p in (helper, driver):
            self.join(p, self.firm)
        made = self.add(person=str(driver.id), expires_on=self.day(5), keeper=str(helper.id))  # may not manage
        self.run_reminders(made["id"])
        self.assertEqual([self.told(p) for p in (self.boss, driver, helper)],
                         [["Expired: Business licence (Driver)"]] * 2 + [[]])
        asha = self.person("Asha")
        own = self.mine("add", {"kind": self.kind, "expires_on": self.day(5)}, asha)
        self.run_reminders(own["id"])
        self.assertEqual((self.told(asha), self.told(self.admin)), (["Expired: Business licence"], []))

    def test_the_day_is_the_place_s_own(self):
        self.at(datetime(2026, 12, 31, 22, 30, tzinfo=timezone.utc))
        with system_context(self.id_of(self.firm)) as ctx:
            self.assertEqual(today(ctx), date(2027, 1, 1))  # already the new year in Dar es Salaam

    # -- for another package ----------------------------------------------------------------------------------------
    def test_a_bidder_gives_records_and_the_buyer_asks_what_is_held(self):
        insured = self.call("credentials.kind.create", {"title": "Insurance"}, self.admin)["id"]
        made, hers, his = self.add(), self.ctx(self.buyer, self.office), self.ctx(self.boss, self.firm)
        needs = [self.kind, insured]
        self.assertEqual([x["state"] for x in credentials.held(his, needs)], ["valid", "missing"])
        credentials.give(his, [made["id"]], to=hers.container.id, owner=BID, subject_id=7)
        self.assertEqual(self.call("credentials.shared.list", {}, self.buyer, self.office)["items"], [])  # sealed
        self.refused("no_such_credential", "credentials.shared.show", {"id": made["id"]}, self.buyer, self.office,
                     error=NotFound)
        self.refused("no_such_credential", "credentials.check.add", {"id": made["id"], "passed": True}, self.buyer,
                     self.office, error=NotFound)
        self.refused("no_such_credential_share", "credentials.record.unshare",
                     {"id": made["id"], "to": self.office["id"]}, self.boss, self.firm, error=NotFound)
        self.assertEqual([str(r["id"]) for r in credentials.given(hers, BID, 7)], [made["id"]])
        self.assertEqual(credentials.given(hers, BID, 8), [])
        credentials.check(hers, made["id"], True, owner=BID, subject_id=7)
        late = date.fromisoformat(self.day(101))
        self.assertEqual([(x["state"], x["passed"]) for x in credentials.held_by(hers, needs, BID, 7)],
                         [("valid", True), ("missing", None)])
        self.assertEqual(credentials.held_by(hers, needs, BID, 7, on=late)[0]["state"], "expired")
        self.assertEqual(credentials.take_back(hers.container.id, BID, 7), 1)
        self.assertEqual(credentials.given(hers, BID, 7), [])
        with self.assertRaises(NotFound):  # only what one keeps can be given
            credentials.give(hers, [made["id"]], to=his.container.id, owner=BID, subject_id=9)

    def test_a_person_s_data_is_given_and_erased(self):
        asha = self.person("Asha")
        self.join(asha, self.firm)
        file = self.file(asha)
        self.mine("add", {"title": "Diploma", "file": file}, asha)
        self.add(person=str(asha.id))
        kept = self.add()
        item = next(x for x in personal_data.all() if x.name == "credentials.records")
        with system_context(self.root.id) as ctx:
            self.assertEqual([c["title"] for c in item.export(ctx, asha.id)["credentials"]],
                             ["Diploma", "Business licence"])
            self.assertEqual(item.erase(ctx, asha.id), 2)
        self.assertEqual([str(r.id) for r in Record.objects.all()], [kept["id"]])
        self.assertFalse(File.objects.filter(id=file).exclude(status="deleted").exists())
