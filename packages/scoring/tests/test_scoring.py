import json
from decimal import Decimal
from uuid import uuid4

from django.core.serializers.json import DjangoJSONEncoder
from django.test import SimpleTestCase
from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound, new_id
from siliconie.kernel.context import Context
from siliconie.kernel.personal import personal_data
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.scoring.domain import entities as e
from siliconie.scoring.domain import rules
from siliconie.scoring.interface import api as scoring
from siliconie.scoring.interface.manage import PERMISSIONS, SCORE

D = Decimal
TENDER = "tender.tender"

CRITERIA = [{"key": "price", "title": "Price", "kind": "lowest", "weight": 60},
            {"key": "method", "title": "Method", "weight": 30, "max": 10, "pass_mark": 5},
            {"key": "team", "title": "Team", "weight": 10, "max": 5}]


class Layers(LayerTests):
    package = "siliconie.scoring"


class Attacks(AttackTests):
    packages = ["scoring"]


class Sums(SimpleTestCase):
    def run_(self, rows, scorers=1, criteria=None, **sheet):
        """rows: label -> (values, [marks of each scorer])."""
        s = e.Sheet(id=uuid4(), container_id=uuid4(), title="T", criteria=rules.criteria(criteria or CRITERIA), **sheet)
        entries = [e.Entry(id=uuid4(), sheet_id=s.id, label=k, position=n, values={x: D(y) for x, y in v[0].items()})
                   for n, (k, v) in enumerate(rows.items())]
        people = [e.Scorer(id=uuid4(), sheet_id=s.id, container_id=s.container_id, person_id=uuid4(),
                           status=e.SUBMITTED, marks={x.id: {k: e.Mark(D(str(p))) for k, p in
                                                             rows[x.label][1][n].items()} for x in entries})
                  for n in range(scorers)]
        return rules.result(s, entries, people)

    def test_the_sums_by_hand(self):
        out = self.run_({"A": ({"price": "100"}, [{"method": 8, "team": 4}, {"method": 7, "team": 5}]),
                         "B": ({"price": "90"}, [{"method": 6, "team": 3}, {"method": 5, "team": 3}])}, scorers=2)
        a, b = out
        # A: 60 x 90/100 = 54; 30 x 7.5/10 = 22.5; 10 x 4.5/5 = 9. B: 60; 30 x 5.5/10 = 16.5; 10 x 3/5 = 6.
        self.assertEqual((a["entry"].label, a["total"], a["rank"]), ("A", D("85.50"), 1))
        self.assertEqual((b["entry"].label, b["total"], b["rank"]), ("B", D("82.50"), 2))
        self.assertEqual((a["parts"]["method"]["average"], a["parts"]["method"]["spread"]), (D("7.50"), D("1")))
        self.assertEqual((a["scored_percent"], b["parts"]["price"]["best"]), (D("78.75"), True))

    def test_the_total_is_the_sum_of_the_rounded_parts(self):
        out = self.run_({k: ({"price": p}, [{"method": 7, "team": 1}]) for k, p in (("A", "3"), ("B", "7"))})
        for r in out:
            self.assertEqual(r["total"], sum(p["points"] for p in r["parts"].values()))
        self.assertEqual(out[1]["parts"]["price"]["points"], D("25.71"))  # 60 x 3/7 = 25.714...

    def test_one_that_fails_has_no_rank_and_its_price_is_no_yardstick(self):
        out = self.run_({"Cheap": ({"price": "10"}, [{"method": 4, "team": 5}]),
                         "Good": ({"price": "100"}, [{"method": 8, "team": 5}])})
        self.assertEqual([(r["entry"].label, r["rank"], r["passed"]) for r in out],
                         [("Good", 1, True), ("Cheap", None, False)])
        self.assertEqual((out[0]["parts"]["price"]["points"], out[1]["failed"], out[1]["total"]),
                         (D("60.00"), ["method"], None))
        low = self.run_({"A": ({"price": "1"}, [{"method": 5, "team": 0}])}, pass_mark=D("40"))[0]  # 15 of 40
        self.assertEqual((low["passed"], low["failed"], low["below_pass_mark"]), (False, [], True))

    def test_equal_totals_share_a_rank_unless_something_breaks_the_tie(self):
        two = [{"key": "a", "title": "A", "weight": 50}, {"key": "b", "title": "B", "weight": 50}]
        rows = {"X": ({}, [{"a": 4, "b": 8}]), "Y": ({}, [{"a": 8, "b": 4}]), "Z": ({}, [{"a": 1, "b": 1}])}
        self.assertEqual([(r["entry"].label, r["rank"], r["tied"]) for r in self.run_(rows, criteria=two)],
                         [("X", 1, True), ("Y", 1, True), ("Z", 3, False)])
        self.assertEqual([(r["entry"].label, r["rank"], r["tied"])
                          for r in self.run_(rows, criteria=two, tie_break="a")],
                         [("Y", 1, False), ("X", 2, False), ("Z", 3, False)])

    def test_the_highest_value_can_be_best(self):
        out = self.run_({"A": ({"years": "5"}, [{}]), "B": ({"years": "20"}, [{}])},
                        criteria=[{"key": "years", "title": "Years", "kind": "highest", "weight": 100}])
        self.assertEqual([(r["entry"].label, r["total"]) for r in out], [("B", D("100.00")), ("A", D("25.00"))])
        self.assertIsNone(out[0]["scored_percent"])


class Scoring(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.place = self.directory.add()
        self.boss_token, self.boss = self.who(*PERMISSIONS)
        self.ann_token, self.ann = self.who(SCORE)
        self.ben_token, self.ben = self.who(SCORE)

    def who(self, *permissions):
        token, actor = self.auth.issue()
        for p in permissions:
            self.grants.grant(actor, p, self.place)
        return token, actor

    def op(self, operation, data=None, token=None, place=None):
        out = self.call(operation, data, token=token or self.boss_token, container=place or self.place).data
        return json.loads(json.dumps(out, cls=DjangoJSONEncoder))

    def refused(self, code, operation, data=None, token=None, error=Conflict, **extra):
        with self.assertRaises(error) as caught:
            self.op(operation, data, token, **extra)
        self.assertEqual(caught.exception.code, code)

    def wrong(self, fields, operation, data=None, token=None):
        with self.assertRaises(Invalid) as caught:
            self.op(operation, data, token)
        self.assertEqual(caught.exception.fields, fields)

    def sheet(self, open_=True, **extra):
        made = self.op("scoring.sheet.create", {"title": "Roof", "criteria": CRITERIA, "needed": 2, **extra})
        self.id = made["id"]
        for label, price in (("A", "100"), ("B", "90")):
            made = self.op("scoring.entry.add", {"sheet": self.id, "label": label, "values": {"price": price}})
        for p in (self.ann, self.ben):
            self.op("scoring.scorer.add", {"sheet": self.id, "person": str(p.id)})
        self.a, self.b = (x["id"] for x in made["entries"])
        return self.op("scoring.sheet.open", {"id": self.id}) if open_ else made

    def score(self, token, a, b):
        marks = {x: {"method": {"points": m}, "team": {"points": t}} for x, (m, t) in ((self.a, a), (self.b, b))}
        self.op("scoring.mine.save", {"id": self.id, "marks": marks}, token)
        return self.op("scoring.mine.submit", {"id": self.id}, token)

    def finish(self):
        self.score(self.ann_token, (8, 4), (6, 3))
        self.score(self.ben_token, (7, 5), (5, 3))
        return self.op("scoring.sheet.close", {"id": self.id})

    def test_from_a_draft_to_a_result(self):
        self.sheet()
        self.assertEqual([s["title"] for s in self.op("scoring.mine.list", token=self.ann_token)["items"]], ["Roof"])
        out = self.finish()
        self.assertEqual([(r["label"], r["total"], r["rank"]) for r in out["results"]],
                         [("A", "85.50", 1), ("B", "82.50", 2)])
        self.assertEqual(out["scorers"][0]["marks"][self.a]["method"]["points"], "8")
        self.assertEqual(self.op("scoring.sheet.show", {"id": self.id})["results"], out["results"])
        self.assertEqual(self.op("scoring.mine.list", token=self.ann_token)["items"], [])
        for operation, data in [("scoring.sheet.close", {"id": self.id}),
                                ("scoring.entry.update", {"sheet": self.id, "id": self.a, "values": {"price": "1"}}),
                                ("scoring.scorer.add", {"sheet": self.id, "person": str(uuid4())}),
                                ("scoring.sheet.remove", {"id": self.id})]:
            with self.subTest(operation):
                self.refused("scoring_finished", operation, data)
        self.refused("scoring_finished", "scoring.mine.take_back", {"id": self.id}, self.ann_token)

    def test_nothing_is_seen_before_it_closes(self):
        self.sheet()
        self.score(self.ann_token, (8, 4), (6, 3))
        shown = self.op("scoring.sheet.show", {"id": self.id})
        self.assertIsNone(shown["results"])
        self.assertFalse(any("values" in x for x in shown["entries"]))
        self.assertFalse(any("marks" in p for p in shown["scorers"]))
        self.assertEqual([(p["status"], p["missing"]) for p in shown["scorers"]], [("submitted", 0), ("scoring", 4)])
        mine = self.op("scoring.mine.show", {"id": self.id}, self.ben_token)
        self.assertEqual((mine["marks"], mine["missing"]), ({}, 4))
        self.assertNotIn("scorers", mine)
        self.assertFalse(any("values" in x for x in mine["entries"]))
        self.op("scoring.sheet.cancel", {"id": self.id, "reason": "No money"})
        shown = self.op("scoring.sheet.show", {"id": self.id})
        self.assertFalse(any("marks" in p for p in shown["scorers"]) or any("values" in x for x in shown["entries"]))

    def test_it_closes_only_when_every_score_is_in(self):
        self.sheet()
        self.refused("scoring_unfinished", "scoring.sheet.close", {"id": self.id})
        self.op("scoring.mine.save", {"id": self.id, "marks": {self.a: {"method": {"points": 3}}}}, self.ann_token)
        self.refused("scoring_scores_missing", "scoring.mine.submit", {"id": self.id}, self.ann_token)
        self.score(self.ann_token, (8, 4), (6, 3))
        self.refused("scoring_handed_in", "scoring.mine.save", {"id": self.id, "marks": {}}, self.ann_token)
        self.op("scoring.mine.step_aside", {"id": self.id, "reason": "My cousin owns B"}, self.ben_token)
        self.refused("scoring_not_scorer", "scoring.mine.save", {"id": self.id, "marks": {}}, self.ben_token)
        self.refused("scoring_too_few_scorers", "scoring.sheet.close", {"id": self.id})
        self.refused("scoring_already_scorer", "scoring.scorer.add", {"sheet": self.id, "person": str(self.ben.id)})
        cat_token, cat = self.who(SCORE)
        self.op("scoring.scorer.add", {"sheet": self.id, "person": str(cat.id)})
        self.score(cat_token, (7, 5), (5, 3))
        out = self.op("scoring.sheet.close", {"id": self.id})
        self.assertEqual((out["results"][0]["total"], out["scorers"][1]["reason"]), ("85.50", "My cousin owns B"))

    def test_scores_handed_in_can_be_taken_back_and_people_taken_off(self):
        self.sheet(needed=1)
        self.refused("scoring_not_handed_in", "scoring.mine.take_back", {"id": self.id}, self.ann_token)
        self.score(self.ann_token, (1, 1), (1, 1))
        self.op("scoring.mine.take_back", {"id": self.id}, self.ann_token)
        self.score(self.ann_token, (8, 4), (6, 3))
        self.score(self.ben_token, (0, 0), (10, 5))
        self.wrong({"reason": "required"}, "scoring.scorer.remove",
                   {"sheet": self.id, "person": str(self.ben.id), "reason": ""})
        self.op("scoring.scorer.remove", {"sheet": self.id, "person": str(self.ben.id), "reason": "Left"})
        self.assertEqual(self.op("scoring.sheet.close", {"id": self.id})["results"][0]["total"], "86.00")

    def test_an_entry_can_be_taken_out_and_is_not_ranked(self):
        self.sheet()
        self.op("scoring.entry.exclude", {"sheet": self.id, "id": self.b, "reason": "Forged licence"})
        self.wrong({"marks": "invalid_scoring_mark"}, "scoring.mine.save",
                   {"id": self.id, "marks": {self.b: {"team": {"points": 1}}}}, self.ann_token)
        for token in (self.ann_token, self.ben_token):
            self.op("scoring.mine.save", {"id": self.id, "marks": {
                self.a: {"method": {"points": 10}, "team": {"points": 5}}}}, token)
            self.op("scoring.mine.submit", {"id": self.id}, token)
        out = self.op("scoring.sheet.close", {"id": self.id})
        self.assertEqual([(r["label"], r["total"]) for r in out["results"]], [("A", "100.00")])
        self.assertEqual(out["entries"][1]["excluded"], "Forged licence")

    def test_what_is_open_is_fixed(self):
        self.sheet(open_=False)
        self.refused("no_such_scoring_sheet", "scoring.mine.show", {"id": self.id}, self.ann_token, error=NotFound)
        self.op("scoring.sheet.open", {"id": self.id})
        for operation, data in [("scoring.sheet.update", {"id": self.id, "criteria": []}),
                                ("scoring.entry.add", {"sheet": self.id, "label": "C"}),
                                ("scoring.entry.update", {"sheet": self.id, "id": self.a, "label": "Z"}),
                                ("scoring.entry.remove", {"sheet": self.id, "id": self.a}),
                                ("scoring.sheet.remove", {"id": self.id})]:
            with self.subTest(operation):
                self.refused("scoring_open", operation, data)

    def test_only_a_whole_sheet_opens(self):
        self.sheet(open_=False)
        self.op("scoring.sheet.update", {"id": self.id, "criteria": CRITERIA[:2]})
        self.refused("scoring_weights_not_100", "scoring.sheet.open", {"id": self.id})
        self.op("scoring.sheet.update", {"id": self.id, "criteria": CRITERIA, "needed": 3})
        self.refused("scoring_too_few_scorers", "scoring.sheet.open", {"id": self.id})
        bare = self.op("scoring.sheet.create", {"title": "Bare", "criteria": CRITERIA})["id"]
        self.refused("scoring_no_entries", "scoring.sheet.open", {"id": bare})
        self.op("scoring.sheet.update", {"id": self.id, "criteria": [{"title": "All", "weight": 100}]})
        shown = self.op("scoring.sheet.show", {"id": self.id})
        self.assertEqual((shown["entries"][0]["values"], shown["criteria"][0]["key"]), ({}, "c1"))  # price went

    def test_wrong_criteria_values_and_marks_are_named(self):
        for given, field, code in [
            ({"title": "A"}, "criteria.1.weight", "invalid_scoring_weight"),
            ({"weight": 5}, "criteria.1.title", "required"),
            ({"title": "A", "weight": 5, "kind": "best"}, "criteria.1.kind", "invalid_scoring_kind"),
            ({"title": "A", "weight": 5, "kind": "lowest", "max": 5}, "criteria.1", "scoring_measured_has_no_points"),
            ({"title": "A", "weight": 5, "max": 5, "pass_mark": 6}, "criteria.1.pass_mark", "invalid_scoring_points"),
            ({"title": "A", "weight": 5, "secret": 1}, "criteria.1", "invalid_scoring_criterion"),
        ]:
            with self.subTest(code):
                self.wrong({field: code}, "scoring.sheet.create", {"title": "T", "criteria": [given]})
        self.wrong({"tie_break": "invalid_scoring_key"}, "scoring.sheet.create",
                   {"title": "T", "criteria": CRITERIA, "tie_break": "colour"})
        self.sheet()
        self.wrong({"values.price": "invalid_scoring_value"}, "scoring.entry.update",
                   {"sheet": self.id, "id": self.a, "values": {"price": "0"}})
        self.wrong({"values": "invalid_scoring_value"}, "scoring.entry.update",
                   {"sheet": self.id, "id": self.a, "values": {"method": "5"}})
        for points in ("11", "-1", "x", None, True, "1.234"):
            with self.subTest(points):
                self.wrong({f"marks.{self.a}.method": "invalid_scoring_mark"}, "scoring.mine.save",
                           {"id": self.id, "marks": {self.a: {"method": {"points": points}}}}, self.ann_token)

    def test_another_place_finds_nothing(self):
        self.sheet()
        other = self.directory.add()
        for p in PERMISSIONS:
            self.grants.grant(self.boss, p, other)
            self.grants.grant(self.ann, p, other)
        self.refused("no_such_scoring_sheet", "scoring.sheet.show", {"id": self.id}, error=NotFound, place=other)
        self.refused("no_such_scoring_sheet", "scoring.sheet.close", {"id": self.id}, error=NotFound, place=other)
        self.refused("no_such_scoring_sheet", "scoring.mine.show", {"id": self.id}, self.ann_token, error=NotFound,
                     place=other)
        self.refused("no_such_scoring_sheet", "scoring.mine.show", {"id": self.id}, error=NotFound)  # not named

    # -- for another package ----------------------------------------------------------------------------------------
    def test_a_package_s_sheet_is_changed_only_by_it_and_prices_can_come_last(self):
        ctx = Context(actor=self.boss, container=self.place, request_id=new_id(), now=timezone.now())
        made = scoring.create(ctx, TENDER, 7, {"title": "Evaluation", "criteria": CRITERIA})
        self.id = str(made["id"])
        self.a, self.b = (str(scoring.add_entry(ctx, TENDER, self.id, f"Bid {n}", subject_id=n)) for n in (1, 2))
        scoring.add_scorer(ctx, TENDER, self.id, self.ann.id)
        scoring.open_sheet(ctx, TENDER, self.id)
        self.refused("scoring_owned_elsewhere", "scoring.sheet.close", {"id": self.id})
        self.refused("scoring_owned_elsewhere", "scoring.entry.exclude",
                     {"sheet": self.id, "id": self.a, "reason": "x"})
        self.score(self.ann_token, (8, 4), (6, 3))
        with self.assertRaises(Conflict) as caught:
            scoring.close(ctx, TENDER, self.id)
        self.assertEqual(caught.exception.code, "scoring_values_missing")
        scoring.set_values(ctx, TENDER, self.id, self.a, {"price": "100"})
        scoring.set_values(ctx, TENDER, self.id, self.b, {"price": "50"})
        out = scoring.close(ctx, TENDER, self.id)["results"]
        self.assertEqual([(r["subject_id"], r["total"]) for r in out], [("2", "84.00"), ("1", "62.00")])
        self.assertEqual([s["status"] for s in scoring.about(ctx, TENDER, 7)], ["closed"])
        self.assertEqual(scoring.show(ctx, self.id)["results"], out)

    def test_a_person_s_data_is_given_and_their_words_erased(self):
        self.sheet()
        self.op("scoring.mine.save", {"id": self.id, "marks": {
            self.a: {"method": {"points": 3, "comment": "Thin"}}}}, self.ann_token)
        item = next(x for x in personal_data.all() if x.name == "scoring.scores")
        self.assertEqual(item.export(None, self.ann.id)["scored"][0]["scores"][0]["comment"], "Thin")
        self.assertEqual(item.erase(None, self.ann.id), 1)
        left = item.export(None, self.ann.id)["scored"][0]["scores"][0]
        self.assertEqual((left["points"], left["comment"]), ("3.00", ""))
