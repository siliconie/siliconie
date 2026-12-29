import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest import mock
from uuid import uuid4

from django.test import SimpleTestCase
from django.utils import timezone as clock

from siliconie.kernel import Conflict, Forbidden, Invalid, KernelError, NotFound
from siliconie.kernel.isolation import system_context
from siliconie.kernel.models import Job
from siliconie.kernel.personal import personal_data
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.notifications.models import Notification
from siliconie.storage.models import File
from siliconie.tender.domain import entities as e
from siliconie.tender.domain import rules
from siliconie.tender.domain.errors import Refused, Rejected
from siliconie.tender.infrastructure import models as m

from support import TenderBase

NOW = datetime(2026, 12, 19, 9, tzinfo=timezone.utc)


class Layers(LayerTests):
    package = "siliconie.tender"


class Attacks(AttackTests):
    packages = ["tender"]


class Rules(SimpleTestCase):
    def tender(self, **extra):
        return e.Tender(id=uuid4(), container_id=uuid4(), title="T", **extra)

    def test_bids_are_taken_up_to_the_deadline_and_not_at_it(self):
        t = self.tender(status=e.OPEN, closes_at=NOW)
        self.assertTrue(rules.takes_bids(t, NOW - timedelta(microseconds=1)))
        self.assertFalse(rules.takes_bids(t, NOW))
        t.status = e.CANCELLED
        self.assertFalse(rules.takes_bids(t, NOW - timedelta(days=1)))

    def test_a_deadline_only_moves_later_and_leaves_time_to_price_again(self):
        t = self.tender(status=e.OPEN, closes_at=NOW + timedelta(hours=5))
        with self.assertRaises(Rejected):
            rules.new_deadline(t, NOW + timedelta(hours=4), NOW, new_bill=False)
        self.assertEqual(rules.new_deadline(t, None, NOW, new_bill=False), t.closes_at)
        with self.assertRaises(Rejected):
            rules.new_deadline(t, None, NOW, new_bill=True)
        later = NOW + timedelta(days=1)
        self.assertEqual(rules.new_deadline(t, later, NOW, new_bill=True), later)

    def test_any_but_the_single_best_needs_a_reason(self):
        def bid(rank, status=e.SUBMITTED):
            return e.Bid(id=uuid4(), tender_id=uuid4(), person_id=uuid4(), status=status, rank=rank)

        first, second, third = bid(1), bid(2), bid(2)
        self.assertFalse(rules.choice_needs_reason(first, [first, second]))
        self.assertTrue(rules.choice_needs_reason(second, [first, second]))
        self.assertTrue(rules.choice_needs_reason(second, [second, third]))
        self.assertFalse(rules.choice_needs_reason(second, [bid(1, e.DECLINED), second]))

    def test_weights_come_to_100(self):
        t = self.tender(closes_at=NOW, criteria=[{"weight": "30"}], price_weight=Decimal("60"))
        with self.assertRaises(Refused):
            rules.may_publish(t, NOW - timedelta(days=1))
        t.price_weight = Decimal("70")
        rules.may_publish(t, NOW - timedelta(days=1))


class Tenders(TenderBase):
    def setUp(self):
        super().setUp()
        self.admin = self.person("Admin")
        self.grant(self.admin, "owner")
        self.buyer, self.office = self.owner("Buyer")
        self.judge = self.person("Judge")
        self.join(self.judge, self.office)
        self.grant(self.judge, "manager", self.office)
        self.asha, self.firm = self.owner("Asha")
        self.baraka, self.works = self.owner("Baraka")
        self.chiku = self.person("Chiku")
        self.kind = self.call("credentials.kind.create", {"title": "Business licence"}, self.admin)["id"]
        self.staff("approvals.flow.set", {"subject_type": "tender.award", "steps": []})

    # -- doing things -----------------------------------------------------------------------------------------------
    def staff(self, operation, data=None, by=None):
        return self.call(operation, data, by or self.buyer, self.office)

    def bidder(self, who, operation, data=None):
        """As Asha or Baraka for their places, or as Chiku for themself."""
        if who is self.chiku:
            return self.call(f"tender.mine.{operation}", data, who, audience="member")
        return self.call(f"tender.bid.{operation}", data, who, self.firm if who is self.asha else self.works)

    def draft(self, **given):
        made = self.staff("tender.tender.create", {"title": "Classroom block"})
        self.staff("boq.bill.load", {"id": made["bill"], "rows": [
            {"kind": "item", "title": "Concrete", "unit": "m3", "quantity": "10", "rate": "777"},
            {"kind": "item", "title": "Doors", "unit": "no", "quantity": "2", "rate": "888"}]})
        return self.staff("tender.tender.update", {"id": made["id"], "closes_at": self.later(days=10), **given})["id"]

    def later(self, **delta):
        return (clock.now() + timedelta(**delta)).isoformat()

    def published(self, **given):
        made = self.draft(**given)
        self.staff("tender.tender.publish", {"id": made})
        return made

    def priced(self, who, tender, concrete, doors="50"):
        """A draft bid with every rate."""
        made = self.bidder(who, "start", {"id": tender})
        self.bidder(who, "save", {"id": made["id"], "lines": self.rates(who, tender, concrete, doors)})
        return made["id"]

    def rates(self, who, tender, *rates):
        lines = self.bidder(who, "tender", {"id": tender})["bill"]["lines"]
        return [{"line": x["id"], "rate": r} for x, r in zip(lines, rates)]

    def bid(self, who, tender, concrete, doors="50"):
        made = self.priced(who, tender, concrete, doors)
        self.assertEqual(self.bidder(who, "submit", {"id": made})["status"], "submitted")
        return made

    def shut(self, tender):
        """The deadline passes, and its job runs."""
        past = clock.now() - timedelta(seconds=1)
        m.Tender.objects.filter(id=tender).update(closes_at=past)
        for job in Job.objects.filter(operation="tender.tender.close", status="queued", input__id=str(tender)):
            if not job.input["soon"]:
                job.input["closes_at"] = past.isoformat()
                job.run_at = clock.now()
                job.save()
        self.settle()

    def opened(self, tender, *scorers):
        self.shut(tender)
        return self.staff("tender.offer.open", {"id": tender, "scorers": [str(s.id) for s in scorers]})

    def evaluated(self, tender):
        self.opened(tender)
        return self.staff("tender.offer.evaluate", {"id": tender})

    def award(self, tender, bid, note="", by=None):
        return self.staff("tender.award.propose", {"id": tender, "bid": bid, "note": note}, by)

    def licence(self, who, days=100):
        data = {"kind": self.kind, "expires_on": self.day(days), "number": "BL-1"}
        if who is self.chiku:
            return self.call("credentials.mine.add", data, who, audience="member")
        return self.call("credentials.record.add", data, who, self.firm if who is self.asha else self.works)

    # -- expecting things -------------------------------------------------------------------------------------------
    def refused(self, code, act, *args, error=Conflict, **kwargs):
        with self.assertRaises(error) as caught:
            act(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def wrong(self, fields, act, *args, **kwargs):
        with self.assertRaises(Invalid) as caught:
            act(*args, **kwargs)
        self.assertEqual(caught.exception.fields, fields)

    def told(self, person, kind):
        return Notification.objects.filter(recipient_id=person.id, type=f"tender.{kind}").count()

    def status(self, who, bid):
        return self.bidder(who, "show", {"id": bid})["status"]

    # -- the whole way ----------------------------------------------------------------------------------------------
    def test_from_a_draft_to_an_accepted_award(self):
        t = self.published()
        cheap, dear = self.bid(self.asha, t, "100"), self.bid(self.baraka, t, "200")
        own = self.bid(self.chiku, t, "150")
        self.assertEqual(self.staff("tender.tender.show", {"id": t})["bids"], 3)
        done = self.evaluated(t)
        self.assertEqual(done["status"], "evaluated")
        rows = self.staff("tender.offer.list", {"id": t})["items"]
        self.assertEqual([(r["id"], r["rank"], r["total"]) for r in rows],
                         [(cheap, 1, "1100.00"), (own, 2, "1600.00"), (dear, 3, "2100.00")])
        self.assertEqual([r["bidder"]["name"] for r in rows], ["Asha Co", "Chiku", "Baraka Co"])
        self.assertEqual(len(self.staff("tender.offer.compare", {"id": t})["offers"]), 3)
        self.assertEqual(self.award(t, cheap)["status"], "awarded")
        self.assertEqual([self.status(w, b) for w, b in
                          ((self.asha, cheap), (self.baraka, dear), (self.chiku, own))], ["won", "lost", "lost"])
        self.assertEqual((self.told(self.asha, "won"), self.told(self.chiku, "lost")), (1, 1))
        seen = self.bidder(self.asha, "answer", {"id": cheap, "accept": True})
        self.assertEqual((seen["award"]["status"], seen["award"]["amount"]), ("accepted", "1100.00"))
        self.assertEqual(self.told(self.buyer, "accepted"), 1)
        self.refused("tender_award_accepted", self.staff, "tender.tender.cancel", {"id": t, "reason": "No"})
        self.refused("tender_nothing_to_accept", self.bidder, self.asha, "answer", {"id": cheap, "accept": True})

    # -- sealed bids ------------------------------------------------------------------------------------------------
    def test_nothing_the_buyer_can_call_tells_who_bid_or_the_price_too_early(self):
        t = self.published(criteria=[{"title": "Method", "weight": "40", "max": "10"}], price_weight="60")
        bids = [self.bid(self.asha, t, "123.45"), self.bid(self.baraka, t, "234.56")]
        names, prices = ("Asha", "Baraka", *bids, self.firm["id"]), ("1334.5", "2445.6", "123.45", "234.56")

        def seen():
            shown = self.staff("tender.tender.show", {"id": t})
            calls = [("tender.tender.list", {}), ("tender.offer.list", {"id": t}), ("boq.bill.list", {}),
                     ("credentials.shared.list", {})]
            calls += [("tender.offer.show", {"id": t, "bid": b}) for b in bids]
            calls += [("scoring.sheet.show", {"id": shown["sheet"]})] if shown["sheet"] else []
            out = [shown]
            for name, data in calls:
                try:
                    out.append(self.staff(name, data))
                except NotFound:
                    pass
            return json.dumps(out)

        early = seen()
        self.refused("tender_still_open", self.staff, "tender.offer.open", {"id": t})
        self.shut(t)
        closed = seen()
        for word in (*names, *prices):
            self.assertNotIn(word, early)
            self.assertNotIn(word, closed)
        self.staff("tender.offer.open", {"id": t, "scorers": [str(self.judge.id)]})
        opened = seen()
        self.assertIn("Asha Co", opened)
        for word in prices:
            self.assertNotIn(word, opened)
        self.refused("tender_not_evaluated", self.staff, "tender.offer.compare", {"id": t})

    def test_no_notice_tells_the_buyer_that_somebody_bid(self):
        t = self.published()
        before = Notification.objects.filter(recipient_id=self.buyer.id).count()
        made = self.bid(self.asha, t, "100")
        self.bidder(self.asha, "withdraw", {"id": made})
        self.assertEqual(Notification.objects.filter(recipient_id=self.buyer.id).count(), before)
        self.assertEqual(self.staff("tender.tender.show", {"id": t})["bids"], 0)

    def test_people_score_before_the_prices_show(self):
        t = self.published(criteria=[{"title": "Method", "weight": "60", "max": "10", "pass_mark": "5"}],
                           price_weight="40")
        a, b = self.bid(self.asha, t, "100"), self.bid(self.baraka, t, "200")
        sheet = self.opened(t, self.judge)["sheet"]
        with self.assertRaises(Conflict):
            self.staff("tender.offer.evaluate", {"id": t})  # a score is missing
        mine = self.staff("scoring.mine.show", {"id": sheet}, self.judge)
        key = next(c["key"] for c in mine["criteria"] if c["title"] == "Method")
        entries = {str(x.id): str(x.entry_id) for x in m.Bid.objects.filter(tender_id=t)}
        self.staff("scoring.mine.save", {"id": sheet, "marks": {
            entries[a]: {key: {"points": "4", "comment": "Thin"}},
            entries[b]: {key: {"points": "9", "comment": "Good"}}}}, self.judge)
        self.staff("scoring.mine.submit", {"id": sheet}, self.judge)
        self.staff("tender.offer.evaluate", {"id": t})
        rows = {r["id"]: r for r in self.staff("tender.offer.list", {"id": t})["items"]}
        self.assertEqual((rows[a]["passed"], rows[b]["passed"], rows[b]["rank"]), (False, True, 1))
        self.refused("tender_bid_did_not_pass", self.award, t, a, "Cheaper")
        self.assertEqual(self.award(t, b)["status"], "awarded")

    def test_rates_of_a_bid_show_only_after_the_evaluation(self):
        t = self.published()
        a = self.bid(self.asha, t, "100")
        self.opened(t)
        before = self.staff("tender.offer.show", {"id": t, "bid": a})
        self.assertIsNone(before["offer"])
        self.assertNotIn("total", before)
        self.staff("tender.offer.evaluate", {"id": t})
        after = self.staff("tender.offer.show", {"id": t, "bid": a})
        self.assertEqual((after["total"], after["offer"]["total"]), ("1100.00", "1100.00"))

    # -- fairness ---------------------------------------------------------------------------------------------------
    def test_bidders_never_see_the_buyer_s_own_rates(self):
        t = self.published()
        for seen in (self.bidder(self.asha, "tender", {"id": t}), self.anyone("tender.public.show", {"id": t})):
            self.assertEqual([x["title"] for x in seen["bill"]["lines"]], ["Concrete", "Doors"])
            self.assertFalse([x for x in seen["bill"]["lines"] if x.get("rate") or x.get("amount")])
            self.assertFalse(seen["bill"].get("total"))

    def test_the_buyer_s_people_cannot_bid(self):
        t = self.published()
        self.refused("tender_own", self.call, "tender.mine.start", {"id": t}, self.judge, audience="member")
        self.refused("tender_own", self.call, "tender.bid.start", {"id": t}, self.buyer, self.office)
        self.join(self.judge, self.firm)
        self.grant(self.judge, "manager", self.firm)
        self.refused("tender_own", self.call, "tender.bid.start", {"id": t}, self.judge, self.firm)

    def test_nobody_judges_a_bidder_they_belong_to(self):
        t = self.published()
        a = self.bid(self.asha, t, "100")
        self.join(self.judge, self.firm)
        self.shut(t)
        self.refused("tender_bidder_s_own", self.staff, "tender.offer.open", {"id": t}, self.judge)
        self.wrong({"scorers": "tender_scorer_bids"}, self.staff, "tender.offer.open",
                   {"id": t, "scorers": [str(self.judge.id)]})
        self.staff("tender.offer.open", {"id": t})
        self.wrong({"scorers": "tender_scorer_bids"}, self.staff, "tender.scorer.add",
                   {"id": t, "person": str(self.judge.id)})
        self.refused("tender_bidder_s_own", self.staff, "tender.offer.disqualify",
                     {"id": t, "bid": a, "reason": "x"}, self.judge)
        self.refused("tender_bidder_s_own", self.staff, "tender.offer.evaluate", {"id": t}, self.judge)

    def test_another_s_bid_and_tender_are_out_of_reach(self):
        t = self.published()
        a = self.bid(self.asha, t, "100")
        for operation, data in (("show", {"id": a}), ("submit", {"id": a}), ("reopen", {"id": a}),
                                ("withdraw", {"id": a}), ("save", {"id": a, "note": "x"}),
                                ("improve", {"id": a, "lines": []}), ("answer", {"id": a, "accept": True})):
            for who in (self.baraka, self.chiku):
                with self.subTest(operation):
                    self.refused("no_such_tender_bid", self.bidder, who, operation, data, error=NotFound)
        self.refused("no_such_tender_bid", self.call, "tender.mine.show", {"id": a}, self.asha, audience="member",
                     error=NotFound)  # Asha themself is not Asha's firm
        for name, data in (("tender.tender.show", {"id": t}), ("tender.tender.cancel", {"id": t, "reason": "x"}),
                           ("tender.offer.list", {"id": t})):
            self.refused("no_such_tender", self.call, name, data, self.baraka, self.works, error=NotFound)
        member = self.person("Member")
        self.join(member, self.firm)
        with self.assertRaises(Forbidden):
            self.call("tender.bid.show", {"id": a}, member, self.firm)

    def test_a_manager_judges_but_does_not_award(self):
        t = self.published()
        a = self.bid(self.asha, t, "100")
        self.evaluated(t)
        with self.assertRaises(Forbidden):
            self.award(t, a, by=self.judge)

    def test_being_left_out_is_told_at_the_end(self):
        t = self.published()
        a, b = self.bid(self.asha, t, "100"), self.bid(self.baraka, t, "200")
        self.opened(t)
        self.staff("tender.offer.disqualify", {"id": t, "bid": a, "reason": "Forged licence"})
        seen = self.bidder(self.asha, "show", {"id": a})
        self.assertEqual((seen["status"], seen["reason"], seen["rank"]), ("submitted", "", None))
        self.staff("tender.offer.evaluate", {"id": t})
        self.refused("tender_bid_is_out", self.award, t, a)
        self.award(t, b)
        seen = self.bidder(self.asha, "show", {"id": a})
        self.assertEqual((seen["status"], seen["reason"]), ("disqualified", "Forged licence"))

    # -- bidding ----------------------------------------------------------------------------------------------------
    def test_a_bid_prices_everything_and_comes_to_something(self):
        t = self.published()
        made = self.bidder(self.asha, "start", {"id": t})["id"]
        self.bidder(self.asha, "save", {"id": made, "lines": self.rates(self.asha, t, "100")})
        with self.assertRaises(KernelError):
            self.bidder(self.asha, "submit", {"id": made})
        self.bidder(self.asha, "save", {"id": made, "lines": self.rates(self.asha, t, "0", "0")})
        self.refused("tender_bid_is_free", self.bidder, self.asha, "submit", {"id": made})
        self.assertEqual(self.status(self.asha, made), "draft")
        self.bidder(self.asha, "save", {"id": made, "lines": self.rates(self.asha, t, "999999999999", "999999999999")})
        with mock.patch.object(e, "MOST_TOTAL", Decimal("1e12")):  # it would stop the others from being evaluated
            self.refused("tender_bid_too_large", self.bidder, self.asha, "submit", {"id": made})
        self.refused("tender_bid_exists", self.bidder, self.asha, "start", {"id": t})

    def test_a_submitted_bid_is_taken_back_and_submitted_again(self):
        t = self.published()
        made = self.bid(self.asha, t, "100")
        self.refused("tender_bid_submitted", self.bidder, self.asha, "save", {"id": made, "note": "x"})
        back = self.bidder(self.asha, "reopen", {"id": made})
        self.assertEqual((back["status"], back["offer"]["total"]), ("draft", "1100.00"))
        self.assertEqual(self.staff("tender.tender.show", {"id": t})["bids"], 0)
        self.bidder(self.asha, "save", {"id": made, "lines": self.rates(self.asha, t, "90", "50")})
        self.assertEqual(self.bidder(self.asha, "submit", {"id": made})["offer"]["total"], "1000.00")
        self.bidder(self.asha, "withdraw", {"id": made})
        self.assertNotEqual(self.bid(self.asha, t, "80"), made)  # and may bid again

    def test_nothing_about_a_bid_changes_after_the_deadline(self):
        t = self.published()
        late, made = self.priced(self.baraka, t, "90"), self.bid(self.asha, t, "100")
        m.Tender.objects.filter(id=t).update(closes_at=clock.now())  # before its job runs
        for who, operation, bid in ((self.baraka, "submit", late), (self.asha, "reopen", made),
                                    (self.asha, "withdraw", made), (self.baraka, "save", late)):
            with self.subTest(operation):
                self.refused("tender_closed_to_bids", self.bidder, who, operation, {"id": bid})
        self.assertEqual(self.status(self.baraka, late), "missed")
        self.refused("tender_closed_to_bids", self.bidder, self.chiku, "start", {"id": t})
        self.staff("tender.offer.open", {"id": t})  # opening closes it when the job is late
        self.assertEqual(m.Bid.objects.get(id=late).status, "missed")
        self.assertEqual(len(self.staff("tender.offer.list", {"id": t})["items"]), 1)

    def test_credentials_are_needed_on_the_closing_day_and_handed_over(self):
        t = self.published(needs=[self.kind])
        made = self.priced(self.asha, t, "100")
        self.refused("tender_credentials_missing", self.bidder, self.asha, "submit", {"id": made})
        self.licence(self.asha, days=3)  # it closes in ten
        self.refused("tender_credentials_missing", self.bidder, self.asha, "submit", {"id": made})
        good = self.licence(self.asha)["id"]
        self.assertEqual(self.bidder(self.asha, "show", {"id": made})["needs"][0]["state"], "valid")
        self.bidder(self.asha, "submit", {"id": made})
        self.licence(self.chiku)
        own = self.bid(self.chiku, t, "120")
        self.opened(t)
        for bid in (made, own):
            seen = self.staff("tender.offer.show", {"id": t, "bid": bid})
            self.assertEqual([n["state"] for n in seen["needs"]], ["valid"])
        seen = self.staff("tender.offer.check", {"id": t, "bid": made, "record": good, "passed": False,
                                                 "note": "Wrong name"})
        self.assertIs(seen["needs"][0]["passed"], False)

    def test_a_tender_that_could_not_be_opened_is_not_published(self):
        t = self.draft(criteria=[{"title": f"C{n}", "weight": "3"} for n in range(30)], price_weight="10")
        self.wrong({"criteria": "too_many"}, self.staff, "tender.tender.publish", {"id": t})
        with mock.patch.object(e, "MAX_BIDS", 1):
            t = self.published()
            self.bid(self.asha, t, "100")
            late = self.priced(self.baraka, t, "100")
            self.refused("tender_full", self.bidder, self.baraka, "submit", {"id": late})

    def test_a_need_must_be_one_everybody_can_hold(self):
        own = self.staff("credentials.kind.create", {"title": "Induction"})["id"]
        self.wrong({"needs": "tender_need_unknown"}, self.draft, needs=[own])

    def test_documents_stay_with_the_bidder_and_open_with_the_bids(self):
        t = self.published(security="5 million")
        made = self.priced(self.asha, t, "100")
        started = self.bidder(self.asha, "upload", {"name": "a.pdf", "content_type": "application/pdf", "size": 9})
        self.assertEqual(str(File.objects.get(id=started["file"]["id"]).container_id), self.firm["id"])
        theirs = self.file(self.baraka, self.works)
        self.wrong({"documents": "tender_file_unknown"}, self.bidder, self.asha, "save",
                   {"id": made, "documents": [theirs]})
        self.bidder(self.asha, "save", {"id": made, "documents": [started["file"]["id"]]})
        self.wrong({"security": "required"}, self.bidder, self.asha, "submit", {"id": made})
        self.bidder(self.asha, "save", {"id": made, "security": "CRDB 12"})
        self.bidder(self.asha, "submit", {"id": made})
        self.opened(t)
        seen = self.staff("tender.offer.show", {"id": t, "bid": made})
        self.assertEqual((seen["security"], [d["name"] for d in seen["documents"]]), ("CRDB 12", ["a.pdf"]))

    # -- method, site visit, notes and the security's amount --------------------------------------------------------
    def test_bidders_see_the_method_and_the_visit_but_never_the_notes(self):
        visit = self.later(days=3)
        t = self.draft(method="open_national", site_visit_at=visit, site_visit="Gate 2, ask for Juma",
                       notes="Budget 40m", security="Bank guarantee", security_amount="500000")
        self.staff("tender.tender.publish", {"id": t})
        views = [self.bidder(self.asha, "tender", {"id": t}), self.bidder(self.chiku, "tender", {"id": t}),
                 self.anyone("tender.public.show", {"id": t})]
        for seen in views:
            self.assertEqual((seen["method"], seen["site_visit"], seen["security_amount"]),
                             ("open_national", "Gate 2, ask for Juma", "500000.00"))
            self.assertTrue(seen["site_visit_at"])
            self.assertNotIn("notes", seen)
            self.assertNotIn("Budget 40m", str(seen))
        # notes can change at any time, and only the buyer's staff can do it
        self.assertEqual(self.staff("tender.tender.note", {"id": t, "notes": "Now 45m"})["notes"], "Now 45m")
        with self.assertRaises(KernelError):
            self.call("tender.tender.note", {"id": t, "notes": "X"}, self.asha, self.firm)

    def test_a_visit_is_still_to_come_and_before_the_deadline(self):
        t = self.draft(site_visit_at=self.later(days=11))
        self.wrong({"site_visit_at": "tender_visit_after_close"}, self.staff, "tender.tender.publish", {"id": t})
        self.staff("tender.tender.update", {"id": t, "site_visit_at": self.later(days=-1)})
        self.wrong({"site_visit_at": "tender_time_past"}, self.staff, "tender.tender.publish", {"id": t})
        cleared = self.staff("tender.tender.update", {"id": t, "no_site_visit": True})
        self.assertEqual((cleared["site_visit_at"], cleared["site_visit"]), (None, ""))
        self.staff("tender.tender.publish", {"id": t})
        self.wrong({"site_visit_at": "tender_visit_after_close"}, self.staff, "tender.tender.amend",
                   {"id": t, "text": "Visit", "site_visit_at": self.later(days=11)})
        moved = self.staff("tender.tender.amend", {"id": t, "text": "Visit", "site_visit_at": self.later(days=4)})
        self.assertTrue(moved["site_visit_at"])

    def test_a_bid_security_must_be_as_much_as_was_asked(self):
        t = self.published(security_amount="500000")
        made = self.priced(self.asha, t, "100")
        self.wrong({"security": "required"}, self.bidder, self.asha, "submit", {"id": made})
        self.bidder(self.asha, "save", {"id": made, "security": "CRDB 12"})
        self.wrong({"security_amount": "tender_security_too_small"}, self.bidder, self.asha, "submit", {"id": made})
        self.bidder(self.asha, "save", {"id": made, "security_amount": "499999.99"})
        self.wrong({"security_amount": "tender_security_too_small"}, self.bidder, self.asha, "submit", {"id": made})
        self.bidder(self.asha, "save", {"id": made, "security_amount": "500000"})
        self.bidder(self.asha, "submit", {"id": made})
        self.opened(t)
        self.assertEqual(self.staff("tender.offer.show", {"id": t, "bid": made})["security_amount"], "500000.00")

    def test_wrong_details_are_refused_and_can_be_cleared(self):
        for bad in ("0", "-5", "1.234", "x", "NaN"):
            with self.subTest(bad):
                self.wrong({"security_amount": "invalid_tender_amount"}, self.draft, security_amount=bad)
        self.wrong({"method": "invalid_tender_choice"}, self.draft, method="raffle")
        t = self.draft(method="quotation", security_amount="5")
        cleared = self.staff("tender.tender.update", {"id": t, "method": "", "security_amount": ""})
        self.assertEqual((cleared["method"], cleared["security_amount"]), ("", None))

    # -- while it is open -------------------------------------------------------------------------------------------
    def test_a_published_tender_changes_only_by_addendum(self):
        t = self.published()
        self.refused("tender_is_open", self.staff, "tender.tender.update", {"id": t, "title": "X"})
        self.refused("tender_is_open", self.staff, "tender.tender.remove", {"id": t})
        a = self.bid(self.asha, t, "100")
        self.wrong({"closes_at": "tender_deadline_sooner"}, self.staff, "tender.tender.amend",
                   {"id": t, "text": "Sooner", "closes_at": self.later(days=2)})
        self.staff("tender.tender.amend", {"id": t, "text": "More time", "closes_at": self.later(days=20)})
        self.assertEqual(self.status(self.asha, a), "submitted")
        self.assertEqual(self.bidder(self.baraka, "tender", {"id": t})["addenda"][0]["text"], "More time")
        self.assertEqual(self.told(self.asha, "amended"), 1)

    def test_credentials_must_hold_on_a_deadline_that_moved(self):
        t = self.published(needs=[self.kind])
        self.licence(self.asha, days=15)
        a = self.bid(self.asha, t, "100")
        self.staff("tender.tender.amend", {"id": t, "text": "More time", "closes_at": self.later(days=20)})
        self.opened(t)
        seen = self.staff("tender.offer.show", {"id": t, "bid": a})
        self.assertEqual(len(seen["needs"]), 1)  # staff see how it stands, and decide

    def test_a_changed_bill_reopens_bids_and_keeps_the_rates_that_fit(self):
        t = self.published()
        a = self.bid(self.asha, t, "100")
        bill = self.staff("tender.tender.show", {"id": t})["bill"]
        doors = self.staff("boq.bill.show", {"id": bill})["lines"][1]["id"]
        self.staff("boq.line.remove", {"bill": bill, "id": doors})
        self.staff("boq.bill.load", {"id": bill, "rows": [
            {"kind": "item", "title": "Windows", "unit": "no", "quantity": "4"}]})
        self.assertNotIn("Windows", json.dumps(self.bidder(self.asha, "tender", {"id": t})))
        self.staff("tender.tender.amend", {"id": t, "text": "Windows, not doors", "new_bill": True})
        seen = self.bidder(self.asha, "show", {"id": a})
        self.assertEqual((seen["status"], seen["changed"], seen["offer"]["total"]), ("draft", True, "1000.00"))
        with self.assertRaises(KernelError):
            self.bidder(self.asha, "submit", {"id": a})  # the windows have no price
        self.bidder(self.asha, "save", {"id": a, "lines": self.rates(self.asha, t, "100", "25")})
        seen = self.bidder(self.asha, "submit", {"id": a})
        self.assertEqual((seen["changed"], seen["offer"]["total"]), (False, "1100.00"))

    def test_questions_are_answered_for_all_without_saying_who_asked(self):
        t = self.published()
        self.priced(self.baraka, t, "100")
        self.bidder(self.asha, "ask", {"id": t, "text": "Which cement?"})
        seen = self.staff("tender.tender.show", {"id": t})["questions"]
        self.assertEqual((seen[0]["text"], self.told(self.buyer, "question")), ("Which cement?", 1))
        for word in (str(self.asha.id), self.firm["id"], "Asha"):
            self.assertNotIn(word, json.dumps(seen))
        self.assertEqual(self.bidder(self.baraka, "tender", {"id": t})["questions"], [])  # until it is answered
        answer = {"question": seen[0]["id"], "answer": "42.5"}
        self.refused("no_such_tender", self.call, "tender.question.answer", answer, self.baraka, self.works,
                     error=NotFound)
        self.staff("tender.question.answer", answer)
        self.assertEqual(self.bidder(self.baraka, "tender", {"id": t})["questions"][0]["answer"], "42.5")
        self.assertEqual((self.told(self.asha, "answer"), self.told(self.baraka, "answer")), (1, 1))
        m.Tender.objects.filter(id=t).update(questions_until=clock.now())
        self.refused("tender_questions_over", self.bidder, self.asha, "ask", {"id": t, "text": "And sand?"})

    def test_only_those_invited_see_an_invited_tender(self):
        t = self.draft(visibility="invited")
        self.refused("tender_nobody_invited", self.staff, "tender.tender.publish", {"id": t})
        self.staff("tender.invitation.add", {"id": t, "place": self.firm["id"]})
        self.staff("tender.invitation.add", {"id": t, "person": str(self.chiku.id)})
        self.refused("no_such_tender", self.bidder, self.asha, "tender", {"id": t}, error=NotFound)  # still a draft
        self.staff("tender.tender.publish", {"id": t})
        self.assertEqual((self.told(self.asha, "invited"), self.told(self.chiku, "invited")), (1, 1))
        for who in (self.asha, self.chiku):
            self.assertEqual([x["id"] for x in self.bidder(who, "invitations", {})["items"]], [t])
        self.assertEqual(self.bidder(self.baraka, "invitations", {})["items"], [])
        self.refused("no_such_tender", self.bidder, self.baraka, "start", {"id": t}, error=NotFound)
        self.refused("no_such_tender", self.anyone, "tender.public.show", {"id": t}, error=NotFound)
        self.assertEqual(self.anyone("tender.public.list", {})["items"], [])

    def test_somebody_invited_while_it_is_open_is_told(self):
        t = self.published()
        self.staff("tender.invitation.add", {"id": t, "place": self.firm["id"]})
        self.assertEqual(self.told(self.asha, "invited"), 1)
        self.staff("tender.invitation.add", {"id": t, "place": self.firm["id"]})
        self.assertEqual(self.told(self.asha, "invited"), 1)  # once

    def test_anyone_finds_public_tenders_that_are_open(self):
        t, hidden = self.published(), self.draft()
        self.assertEqual([x["id"] for x in self.anyone("tender.public.list", {"text": "classroom"})["items"]], [t])
        self.assertEqual(self.anyone("tender.public.list", {"category": "goods"})["items"], [])
        self.refused("no_such_tender", self.anyone, "tender.public.show", {"id": hidden}, error=NotFound)
        self.shut(t)
        self.assertEqual(self.anyone("tender.public.list", {})["items"], [])
        self.assertEqual(self.anyone("tender.public.show", {"id": t})["status"], "closed")

    def test_a_draft_bid_is_reminded_and_a_moved_deadline_leaves_the_old_job_idle(self):
        t = self.published()
        self.priced(self.asha, t, "100")
        jobs = Job.objects.filter(operation="tender.tender.close", status="queued")
        old = list(jobs.values_list("id", flat=True))
        self.staff("tender.tender.amend", {"id": t, "text": "More time", "closes_at": self.later(days=20)})
        Job.objects.filter(id__in=old).update(run_at=clock.now())
        self.settle()
        self.assertEqual((self.staff("tender.tender.show", {"id": t})["status"], self.told(self.asha, "closing")),
                         ("open", 0))
        Job.objects.filter(id__in=[j.id for j in jobs.all() if j.input["soon"]]).update(run_at=clock.now())
        self.settle()
        self.assertEqual(self.told(self.asha, "closing"), 1)

    # -- cancelling -------------------------------------------------------------------------------------------------
    def test_cancelling_before_the_opening_keeps_bids_sealed(self):
        t = self.published(needs=[self.kind])
        self.licence(self.asha)
        a = self.bid(self.asha, t, "100")
        self.wrong({"reason": "required"}, self.staff, "tender.tender.cancel", {"id": t, "reason": " "})
        self.staff("tender.tender.cancel", {"id": t, "reason": "No money"})
        self.assertEqual(self.staff("tender.offer.list", {"id": t})["items"], [])
        self.refused("no_such_tender_bid", self.staff, "tender.offer.show", {"id": t, "bid": a}, error=NotFound)
        self.refused("tender_is_cancelled", self.staff, "tender.offer.open", {"id": t})
        self.assertEqual(self.told(self.asha, "cancelled"), 1)
        self.assertEqual(self.bidder(self.asha, "tender", {"id": t})["reason"], "No money")

    def test_cancelling_while_bids_are_judged_or_an_award_waits(self):
        t = self.published()
        self.bid(self.asha, t, "100")
        self.opened(t)
        self.assertEqual(self.staff("tender.tender.cancel", {"id": t, "reason": "Flood"})["status"], "cancelled")
        t, _, _ = self.waiting()
        out = self.staff("tender.tender.cancel", {"id": t, "reason": "Flood"})
        self.assertEqual((out["status"], out["awards"][0]["status"]), ("cancelled", "taken_back"))

    # -- awarding ---------------------------------------------------------------------------------------------------
    def waiting(self):
        """A tender whose award waits for approval."""
        self.staff("approvals.flow.clear", {"subject_type": "tender.award"})
        t = self.published()
        a = self.bid(self.asha, t, "100")
        self.evaluated(t)
        out = self.award(t, a)
        self.assertEqual(out["status"], "awarding")
        return t, a, out["awards"][-1]["approval"]["id"]

    def test_an_award_waits_for_somebody_else_s_approval(self):
        t, a, request = self.waiting()
        self.assertEqual(self.status(self.asha, a), "submitted")
        with self.assertRaises(KernelError):
            self.staff("approvals.request.decide", {"id": request, "answer": "approve"})  # whoever proposed it
        self.staff("approvals.request.decide", {"id": request, "answer": "approve"}, self.judge)
        self.assertEqual(self.staff("tender.tender.show", {"id": t})["status"], "awarded")
        self.assertEqual(self.status(self.asha, a), "won")

    def test_a_refused_or_withdrawn_award_can_be_proposed_again(self):
        t, a, request = self.waiting()
        self.staff("approvals.request.decide", {"id": request, "answer": "reject", "note": "Why?"}, self.judge)
        self.assertEqual(self.staff("tender.tender.show", {"id": t})["status"], "evaluated")
        again = self.award(t, a)["awards"][-1]["approval"]["id"]
        self.staff("approvals.request.withdraw", {"id": again})
        self.assertEqual(self.staff("tender.tender.show", {"id": t})["status"], "evaluated")
        self.award(t, a)
        out = self.staff("tender.award.take_back", {"id": t})
        self.assertEqual((out["status"], [x["status"] for x in out["awards"]]),
                         ("evaluated", ["refused", "taken_back", "taken_back"]))

    def test_another_than_the_best_needs_a_reason_and_a_declined_award_goes_on(self):
        t = self.published()
        a, b = self.bid(self.asha, t, "100"), self.bid(self.baraka, t, "200")
        self.evaluated(t)
        self.wrong({"note": "required"}, self.award, t, b)
        self.award(t, a)
        self.wrong({"reason": "required"}, self.bidder, self.asha, "answer", {"id": a, "accept": False})
        self.bidder(self.asha, "answer", {"id": a, "accept": False, "reason": "Too busy"})
        self.assertEqual(self.staff("tender.tender.show", {"id": t})["status"], "evaluated")
        self.refused("tender_bid_is_out", self.award, t, a)
        self.assertEqual(self.award(t, b)["status"], "awarded")  # now the best there is
        self.assertEqual(self.status(self.baraka, b), "won")

    def test_a_winner_who_does_not_answer_is_passed_over(self):
        t = self.published()
        a, b = self.bid(self.asha, t, "100"), self.bid(self.baraka, t, "200")
        self.evaluated(t)
        self.award(t, a)
        self.wrong({"reason": "required"}, self.staff, "tender.award.take_back", {"id": t})
        self.staff("tender.award.take_back", {"id": t, "reason": "No answer for a month"})
        self.assertEqual((self.status(self.asha, a), self.told(self.asha, "lapsed")), ("declined", 1))
        self.refused("tender_nothing_to_accept", self.bidder, self.asha, "answer", {"id": a, "accept": True})
        self.award(t, b)
        self.bidder(self.baraka, "answer", {"id": b, "accept": True})
        self.refused("tender_award_accepted", self.staff, "tender.award.take_back", {"id": t, "reason": "x"})

    def test_a_better_price_is_asked_of_one_and_only_goes_down(self):
        t = self.published()
        a, b = self.bid(self.asha, t, "100"), self.bid(self.baraka, t, "200")
        self.evaluated(t)
        self.refused("tender_improvement_not_asked", self.bidder, self.asha, "improve",
                     {"id": a, "lines": self.rates(self.asha, t, "1")})
        self.staff("tender.offer.ask_improve", {"id": t, "bid": a, "note": "Concrete is dear"})
        self.assertEqual(self.bidder(self.asha, "show", {"id": a})["improve"], "Concrete is dear")
        self.wrong({"lines": "tender_not_lower"}, self.bidder, self.asha, "improve",
                   {"id": a, "lines": self.rates(self.asha, t, "101")})
        self.bidder(self.asha, "improve", {"id": a, "lines": self.rates(self.asha, t, "90")})
        self.refused("tender_improvement_not_asked", self.bidder, self.baraka, "improve",
                     {"id": b, "lines": self.rates(self.baraka, t, "1")})
        row = self.staff("tender.offer.list", {"id": t})["items"][0]
        self.assertEqual((row["total"], row["improved_total"], row["rank"]), ("1100.00", "1000.00", 1))
        self.assertEqual(self.award(t, a)["awards"][0]["amount"], "1000.00")

    def test_the_result_shows_only_when_the_buyer_says_so(self):
        for shown in (False, True):
            with self.subTest(shown):
                t = self.published(show_result=shown)
                a = self.bid(self.asha, t, "100")
                self.evaluated(t)
                self.assertEqual(self.anyone("tender.public.show", {"id": t})["status"], "closed")
                self.award(t, a)
                seen = self.anyone("tender.public.show", {"id": t})
                self.assertEqual(seen["result"], {"winner": "Asha Co", "amount": "1100.00", "currency": "TZS"}
                                 if shown else None)

    def test_a_tender_nobody_bid_on_is_cancelled(self):
        t = self.published()
        self.shut(t)
        self.assertEqual(self.told(self.buyer, "closed"), 1)
        self.refused("tender_no_bids", self.staff, "tender.offer.open", {"id": t})

    # -- people's data ----------------------------------------------------------------------------------------------
    def test_a_person_s_data_is_given_and_erased(self):
        kept, dropped = self.published(), self.published()
        bid, _ = self.bid(self.chiku, kept, "100"), self.priced(self.chiku, dropped, "100")
        self.bidder(self.chiku, "ask", {"id": kept, "text": "Which cement?"})
        m.Bid.objects.filter(id=bid).update(note="Call me")
        data = next(d for d in personal_data.all() if d.name == "tender.bids")
        with system_context(self.root.id) as ctx:
            given = data.export(ctx, self.chiku.id)
            self.assertEqual((len(given["bids"]), given["questions"][0]["text"]), (2, "Which cement?"))
            data.erase(ctx, self.chiku.id)
        left = m.Bid.objects.get()
        self.assertEqual((str(left.id), left.note, left.status), (bid, "", "submitted"))
        self.assertIsNone(m.Question.objects.get().person_id)
