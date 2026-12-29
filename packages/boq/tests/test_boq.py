from decimal import Decimal
from uuid import uuid4

from django.test import SimpleTestCase
from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound, new_id
from siliconie.kernel.context import Context
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.boq.domain import rules
from siliconie.boq.domain.errors import Rejected
from siliconie.boq.interface import api as boq
from siliconie.boq.interface.manage import PERMISSIONS

D = Decimal

ROWS = [
    {"kind": "section", "title": "Substructure"},
    {"title": "Excavate trenches", "unit": "m3", "quantity": "100", "rate": "5000"},
    {"title": "Concrete", "unit": "m3", "quantity": "12.5", "rate": "300000",
     "specs": [{"key": "strength", "label": "Strength (MPa)", "op": "gte", "value": "25"}]},
    {"kind": "section", "title": "Walls"},
    {"title": "Blockwork", "unit": "m2", "quantity": "200", "rate": "20000"},
    {"kind": "section", "title": "Openings", "level": 2},
    {"title": "Door allowance", "unit": "sum", "quantity": "1", "rate": "400000", "provisional": True},
]
FULL = {"Excavate trenches": "4000", "Concrete": "310000", "Blockwork": "18000"}


class Layers(LayerTests):
    package = "siliconie.boq"


class Attacks(AttackTests):
    packages = ["boq"]


class Rules(SimpleTestCase):
    def test_quantities_and_rates_are_exact_or_refused(self):
        self.assertEqual(rules.quantity("12.3456"), D("12.3456"))
        for bad in ("0", "-1", "x", "", None, True, "1.23456", "NaN", "Infinity", "1e30"):
            with self.subTest(bad), self.assertRaises(Rejected):
                rules.quantity(bad)
        self.assertEqual(rules.rate("0"), D("0.00"))
        for bad in ("-1", "1.005", "x", None, "1e20"):
            with self.subTest(bad), self.assertRaises(Rejected):
                rules.rate(bad)
        self.assertEqual(rules.amount(D("0.3333"), D("100")), D("33.33"))

    def test_specs_are_checked_against_what_is_offered(self):
        wanted = rules.specs([{"key": "grade", "op": "gte", "value": "25"},
                              {"key": "moisture", "op": "between", "value": "5", "max": 10},
                              {"key": "colour", "op": "eq", "value": "Grey"},
                              {"key": "origin", "op": "text"},
                              {"key": "ash", "op": "lte", "value": 3, "required": False}])

        def oks(**said):
            return [c["ok"] for c in rules.check_specs(wanted, said)]

        self.assertEqual(oks(grade="26.4", moisture=7, colour="grey", origin="Geita"), [True, True, True, None, None])
        self.assertEqual(oks(grade="24", moisture="11", colour="red", ash="4"), [False, False, False, None, False])
        self.assertEqual(oks(), [False, False, False, None, None])
        for bad in ([{"key": "a", "op": "gte", "value": "much"}], [{"key": "a", "op": "between", "value": 5, "max": 1}],
                    [{"key": "a"}, {"key": "a"}], [{"op": "text"}], [{"key": "a", "op": "like", "value": 1}],
                    ["a"], {}):
            with self.subTest(bad), self.assertRaises(Rejected):
                rules.specs(bad)


class Boq(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.place = self.directory.add()
        self.token, self.boss = self.auth.issue()
        for p in PERMISSIONS:
            self.grants.grant(self.boss, p, self.place)
        self.ctx = self.context(self.place)

    def context(self, place):
        return Context(actor=self.boss, container=place, request_id=new_id(), now=timezone.now())

    def op(self, operation, data=None, place=None):
        return self.call(operation, data, token=self.token, container=place or self.place).data

    def refused(self, code, operation, data=None):
        with self.assertRaises(Conflict) as caught:
            self.op(operation, data)
        self.assertEqual(caught.exception.code, code)
        return str(caught.exception)

    def wrong(self, fields, operation, data=None):
        with self.assertRaises(Invalid) as caught:
            self.op(operation, data)
        self.assertEqual(caught.exception.fields, fields)

    def conflict(self, code, call, *args, **kwargs):
        with self.assertRaises(Conflict) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return str(caught.exception)

    def bill(self, rows=ROWS):
        made = self.op("boq.bill.create", {"title": "Classroom block"})
        return self.op("boq.bill.load", {"id": str(made["id"]), "rows": rows})

    def line(self, shown, title):
        return next(x for x in shown["lines"] if x["title"] == title)

    def ids(self, shown):
        return {x["title"]: str(x["id"]) for x in shown["lines"]}

    def frozen(self, bill, note=""):
        return self.op("boq.version.freeze", {"bill": str(bill["id"]), "note": note})

    def offer(self, version, rates, **extra):
        ids = self.ids(version)
        made = boq.offer_start(version["id"], "tender.bid", uuid4())
        return boq.offer_set(made["id"], [{"line": ids[k], "rate": v, **extra.get(k, {})} for k, v in rates.items()])

    # -- writing ----------------------------------------------------------------------------------------------------
    def test_loaded_rows_are_numbered_and_totalled_by_section(self):
        shown = self.bill()
        self.assertEqual([(x["number"], x["title"]) for x in shown["lines"]], [
            ("1", "Substructure"), ("1.1", "Excavate trenches"), ("1.2", "Concrete"), ("2", "Walls"),
            ("2.1", "Blockwork"), ("2.2", "Openings"), ("2.2.1", "Door allowance")])
        self.assertEqual(self.line(shown, "Concrete")["amount"], "3750000.00")
        self.assertEqual(self.line(shown, "Concrete")["quantity"], "12.5")
        self.assertEqual(self.line(shown, "Substructure")["total"], "4250000.00")
        self.assertEqual(self.line(shown, "Walls")["total"], "4400000.00")
        self.assertEqual((shown["total"], shown["unpriced"]), ("8650000.00", 0))

    def test_a_wrong_row_is_named_and_nothing_is_loaded(self):
        made = self.op("boq.bill.create", {"title": "B"})
        for rows, fields in [
            ([ROWS[1], {"title": "X", "quantity": "-2"}], {"rows.2.quantity": "invalid_boq_quantity"}),
            ([{"kind": "section", "title": "Deep", "level": 2}], {"rows.1.level": "invalid_boq_level"}),
            ([{"kind": "section", "title": "S", "rate": "5"}], {"rows.1.kind": "boq_section_has_no_price"}),
            (["x"], {"rows.1": "object_expected"}),
            ([{"title": "X", "provisional": "yes"}], {"rows.1.provisional": "invalid"}),
            ([{"kind": "section", "title": "S", "level": n} for n in range(1, 6)], {"rows.5.level": "boq_too_deep"}),
        ]:
            with self.subTest(fields):
                self.wrong(fields, "boq.bill.load", {"id": str(made["id"]), "rows": rows})
        self.assertEqual(self.op("boq.bill.show", {"id": str(made["id"])})["lines"], [])

    def test_lines_are_added_changed_moved_and_removed(self):
        bill = self.bill()
        b, ids = str(bill["id"]), self.ids(bill)
        out = self.op("boq.line.add", {"bill": b, "title": "Hardcore", "unit": "m3", "quantity": "10",
                                       "section": ids["Substructure"], "after": ids["Excavate trenches"]})
        self.assertEqual((out["line"]["number"], out["total"]), ("1.2", None))  # one line has no rate yet
        hard = str(out["line"]["id"])
        self.assertEqual(self.op("boq.line.update", {"bill": b, "id": hard, "rate": "1000"})["total"], "8660000.00")
        moved = self.op("boq.line.move", {"bill": b, "id": hard, "section": ids["Openings"]})
        self.assertEqual(moved["line"]["number"], "2.2.1")
        self.wrong({"section": "invalid_boq_section"}, "boq.line.move",
                   {"bill": b, "id": ids["Walls"], "section": ids["Openings"]})  # into itself
        self.wrong({"after": "invalid_boq_section"}, "boq.line.move",
                   {"bill": b, "id": hard, "section": ids["Walls"], "after": ids["Concrete"]})
        self.assertEqual(self.op("boq.line.move", {"bill": b, "id": ids["Walls"]})["line"]["number"], "1")
        self.assertEqual(self.op("boq.line.remove", {"bill": b, "id": ids["Walls"]})["total"], "4250000.00")
        self.assertEqual([x["number"] for x in self.op("boq.bill.show", {"id": b})["lines"]], ["1", "1.1", "1.2"])

    def test_moving_a_section_cannot_take_it_too_deep(self):
        bill = self.bill([{"kind": "section", "title": f"L{n}", "level": n} for n in range(1, 5)]
                         + [{"kind": "section", "title": "Other"}])
        ids = self.ids(bill)
        self.wrong({"section": "boq_too_deep"}, "boq.line.move",
                   {"bill": str(bill["id"]), "id": ids["Other"], "section": ids["L4"]})

    def test_a_copy_has_its_own_lines(self):
        bill = self.bill()
        made = self.op("boq.bill.copy", {"id": str(bill["id"]), "title": "Block B"})
        self.assertEqual((made["title"], made["total"], made["versions"]), ("Block B", bill["total"], 0))
        self.assertEqual([x["number"] for x in made["lines"]], [x["number"] for x in bill["lines"]])
        self.assertFalse({x["id"] for x in made["lines"]} & {x["id"] for x in bill["lines"]})

    def test_another_place_finds_nothing(self):
        bill = self.bill()
        version, other = self.frozen(bill), self.directory.add()
        for p in PERMISSIONS:
            self.grants.grant(self.boss, p, other)
        line = str(bill["lines"][0]["id"])
        started = self.op("boq.measurement.start", {"bill": str(bill["id"])})
        for operation, data in [
            ("boq.bill.show", {"id": str(bill["id"])}), ("boq.version.show", {"id": str(version["id"])}),
            ("boq.version.list", {"bill": str(bill["id"])}), ("boq.measurement.list", {"bill": str(bill["id"])}),
            ("boq.line.remove", {"bill": str(bill["id"]), "id": line}),
            ("boq.measurement.start", {"bill": str(bill["id"])}),
            ("boq.measurement.finish", {"id": str(started["id"])}),
        ]:
            with self.subTest(operation), self.assertRaises(NotFound):
                self.op(operation, data, place=other)
        own = self.op("boq.bill.create", {"title": "Mine"}, place=other)
        with self.assertRaises(NotFound):  # a line of another bill
            self.op("boq.line.remove", {"bill": str(own["id"]), "id": line}, place=other)
        self.assertEqual(len(self.op("boq.bill.list", place=other)["items"]), 1)

    # -- versions ---------------------------------------------------------------------------------------------------
    def test_a_version_stays_as_it_was_and_changes_are_told(self):
        bill = self.bill()
        b, ids = str(bill["id"]), self.ids(bill)
        one = self.frozen(bill)
        self.op("boq.line.update", {"bill": b, "id": ids["Blockwork"], "quantity": "250"})
        self.op("boq.line.remove", {"bill": b, "id": ids["Excavate trenches"]})
        self.op("boq.line.add", {"bill": b, "title": "Paint", "unit": "m2", "quantity": "50"})
        two = self.frozen(bill, "Addendum 1")
        self.assertEqual(self.op("boq.version.show", {"id": str(one["id"])})["total"], "8650000.00")
        self.assertEqual((two["number"], two["total"]), (2, None))  # Paint has no rate
        found = self.op("boq.version.changes", {"old": str(one["id"]), "new": str(two["id"])})["items"]
        self.assertEqual([(c["change"], c["line"]["title"], c["fields"]) for c in found], [
            ("changed", "Blockwork", ["quantity"]), ("added", "Paint", []), ("removed", "Excavate trenches", [])])
        self.assertEqual([v["number"] for v in self.op("boq.version.list", {"bill": b})["items"]], [1, 2])
        self.refused("boq_has_versions", "boq.bill.remove", {"id": b})
        self.refused("boq_currency_fixed", "boq.bill.update", {"id": b, "currency": "USD"})
        self.op("boq.bill.update", {"id": b, "status": "archived"})
        self.refused("boq_archived", "boq.version.freeze", {"bill": b})

    def test_only_a_finished_bill_freezes_and_the_lines_in_the_way_are_named(self):
        bill = self.bill([{"title": "A", "unit": "m", "quantity": "1"}, {"title": "B", "unit": "m"},
                          {"title": "C", "unit": "sum", "quantity": "1", "provisional": True}])
        text = self.refused("boq_lines_unfinished", "boq.version.freeze", {"bill": str(bill["id"])})
        self.assertTrue(text.endswith(": 2, 3"), text)
        empty = self.op("boq.bill.create", {"title": "Empty"})
        self.refused("boq_empty", "boq.version.freeze", {"bill": str(empty["id"])})
        self.refused("boq_not_frozen", "boq.measurement.start", {"bill": str(empty["id"])})

    def test_people_pricing_a_bill_never_see_the_owner_s_rates(self):
        shown = boq.version(self.frozen(self.bill())["id"], blank=True)
        self.assertNotIn("total", shown)
        self.assertEqual({x["title"]: x["rate"] for x in shown["lines"] if x["kind"] == "item"},
                         {"Excavate trenches": None, "Concrete": None, "Blockwork": None,
                          "Door allowance": "400000.00"})
        self.assertFalse(any("total" in x for x in shown["lines"]))
        self.assertIsNone(self.line(shown, "Concrete")["amount"])

    # -- offers -----------------------------------------------------------------------------------------------------
    def test_an_offer_for_part_of_the_bill_never_has_the_lowest_total(self):
        version = self.frozen(self.bill())
        full = self.offer(version, FULL, Concrete={"specs": {"strength": "30"}})
        self.assertEqual((full["total"], full["complete"]), ("8275000.00", True))  # with the door allowance
        part = self.offer(version, {"Blockwork": "1000"})
        text = self.conflict("boq_offer_incomplete", boq.offer_submit, part["id"])
        self.assertTrue(text.endswith(": 1.1, 1.2"), text)
        boq.offer_submit(full["id"])
        boq.offer_submit(part["id"], partial=True)
        weak = self.offer(version, {**FULL, "Concrete": "300000"}, Concrete={"specs": {"strength": "20"}})
        boq.offer_submit(weak["id"])
        out = boq.compare(version["id"], [part["id"], full["id"], weak["id"]])
        self.assertEqual([r["offer"] for r in out["offers"]], [weak["id"], full["id"], part["id"]])
        self.assertEqual([r["lowest_total"] for r in out["offers"]], [True, False, False])
        self.assertEqual([r["specs_failed"] for r in out["offers"]], [1, 0, 0])
        self.assertEqual(out["offers"][2]["missing"], ["1.1", "1.2"])
        self.assertEqual(out["lowest_total"], weak["total"])
        block = self.ids(version)["Blockwork"]
        cells = [next(c for c in r["cells"] if str(c["line"]) == block) for r in out["offers"]]
        self.assertEqual([c["lowest"] for c in cells], [False, False, True])

    def test_an_offer_with_nothing_but_the_owner_s_sums_is_never_submitted(self):
        version = self.frozen(self.bill())
        self.conflict("boq_offer_incomplete", boq.offer_submit, self.offer(version, {})["id"], partial=True)

    def test_offers_follow_the_version(self):
        version = self.frozen(self.bill())
        ids = self.ids(version)
        made = boq.offer_start(version["id"], "tender.bid", 1)
        for lines, code in [
            ([{"line": ids["Door allowance"], "rate": "1"}], "invalid_boq_offer"),  # the owner's to set
            ([{"line": ids["Walls"], "rate": "1"}], "invalid_boq_offer"),
            ([{"line": str(uuid4()), "rate": "1"}], "invalid_boq_offer"),
            ([{"line": ids["Concrete"], "rate": "1"}] * 2, "invalid_boq_offer"),
            ([{"line": ids["Concrete"], "rate": "1", "quantity": "13"}], "boq_offer_over_quantity"),
            ([{"line": ids["Concrete"]}], "invalid_boq_rate"), ("x", "invalid_boq_offer"),
        ]:
            with self.subTest(code=code, lines=lines), self.assertRaises(Invalid) as caught:
                boq.offer_set(made["id"], lines)
            self.assertEqual(caught.exception.fields, {"lines": code})
        short = boq.offer_set(made["id"], [{"line": ids[k], "rate": v, "quantity": "10" if k == "Concrete" else None}
                                           for k, v in FULL.items()])
        self.assertFalse(short["complete"])

    def test_a_negotiated_price_is_a_new_offer_and_the_old_one_stays(self):
        version = self.frozen(self.bill())
        concrete = self.ids(version)["Concrete"]
        first = self.offer(version, FULL, Concrete={"specs": {"strength": "30"}, "lead_days": 7})
        lower = [{"line": concrete, "rate": "290000"}]
        self.conflict("boq_offer_not_submitted", boq.offer_revise, first["id"], lower)
        boq.offer_submit(first["id"])
        self.conflict("boq_offer_submitted", boq.offer_set, first["id"], [])
        second = boq.offer_revise(first["id"], lower, "Agreed by phone")
        self.assertEqual((second["revision"], second["revises"], second["total"]), (2, first["id"], "8025000.00"))
        kept = next(x for x in second["lines"] if str(x["line"]) == concrete)
        self.assertEqual((kept["specs"], kept["lead_days"]), ({"strength": "30"}, 7))
        self.assertEqual(boq.offer(first["id"])["total"], "8275000.00")
        self.conflict("boq_offer_revised", boq.offer_revise, first["id"], lower)

    # -- measurements -----------------------------------------------------------------------------------------------
    # -- codes, workings and rate only ------------------------------------------------------------------------------
    TRENCH = {"code": "A", "title": "Excavate " + "x" * 600, "unit": "(house unit) x (month)", "quantity": "24",
              "rate": "5000", "origin": "SUBSTRUCTURE_4_2",
              "workings": [{"values": {"Length": 12, "Number": "2"}, "total": 24}]}
    ROCK = {"code": "B", "title": "Extra for rock", "unit": "m3", "quantity": "0", "rate": "90000"}

    def test_an_item_keeps_its_code_and_origin_and_how_its_quantity_came_about(self):
        shown = self.bill([{"kind": "section", "title": "Trenches", "code": "61.00"}, self.TRENCH, self.ROCK])
        section, trench, rock = shown["lines"]
        self.assertEqual((section["code"], trench["code"], trench["origin"]), ("61.00", "A", "SUBSTRUCTURE_4_2"))
        self.assertEqual(trench["workings"], [{"values": {"Length": "12", "Number": "2"}, "total": "24.0000"}])
        self.assertEqual((trench["rate_only"], rock["rate_only"], rock["quantity"], rock["amount"]),
                         (False, True, "0", "0.00"))
        self.assertEqual(shown["total"], "120000.00")
        copied = self.op("boq.bill.copy", {"id": str(shown["id"])})
        self.assertEqual([x["code"] for x in copied["lines"]], ["61.00", "A", "B"])
        changed = self.op("boq.line.update", {"bill": str(shown["id"]), "id": str(trench["id"]), "code": "C",
                                              "workings": []})["line"]
        self.assertEqual((changed["code"], changed["workings"], changed["origin"]), ("C", [], "SUBSTRUCTURE_4_2"))
        for bad in ([{"total": "1"}], [{"values": {}, "total": "x"}], [{"values": {"L": [1]}, "total": "1"}], "x"):
            with self.subTest(bad):
                self.wrong({"rows.1.workings": "invalid_boq_workings"}, "boq.bill.load",
                           {"id": str(shown["id"]), "rows": [{**self.ROCK, "workings": bad}]})
        self.wrong({"rows.1.kind": "boq_section_has_no_price"}, "boq.bill.load",
                   {"id": str(shown["id"]), "rows": [{"kind": "section", "title": "S",
                                                      "workings": self.TRENCH["workings"]}]})

    def test_people_pricing_see_the_workings_only_if_the_owner_shows_them(self):
        bill = self.bill([self.TRENCH])
        hidden = self.frozen(bill)
        self.op("boq.bill.update", {"id": str(bill["id"]), "show_workings": True})
        shown = self.frozen(bill)
        for version, there in ((hidden, False), (shown, True)):
            line = boq.version(version["id"], blank=True)["lines"][0]
            self.assertEqual(("workings" in line, "origin" in line, line["code"]), (there, False, "A"))
            offer = self.offer(version, {self.TRENCH["title"]: "1"})
            boq.offer_submit(offer["id"])
            self.assertEqual("workings" in boq.priced(version["id"], offer["id"])["lines"][0], there)
            self.assertIn("workings", boq.version(version["id"], blank=False)["lines"][0])

    def test_a_version_frozen_before_these_fields_still_opens(self):
        from siliconie.boq.infrastructure import models as m

        version = self.frozen(self.bill())
        kept = m.Version.objects.get(id=version["id"])
        for line in kept.lines:
            for field in ("code", "origin", "workings"):
                del line[field]
        kept.save()
        line = boq.version(version["id"], blank=False)["lines"][1]
        self.assertEqual((line["code"], line["origin"], line["workings"]), ("", "", []))

    def test_a_rate_only_item_must_be_priced_and_cannot_be_raised_unseen(self):
        rock, trench = self.ROCK["title"], self.TRENCH["title"]
        version = self.frozen(self.bill([self.TRENCH, self.ROCK]))
        offer = self.offer(version, {trench: "4000"})
        self.assertFalse(offer["complete"])
        self.assertIn("2", self.conflict("boq_offer_incomplete", boq.offer_submit, offer["id"]))
        offer = self.offer(version, {trench: "4000", rock: "80000"}, **{rock: {"quantity": "0"}})
        self.assertEqual((offer["complete"], offer["total"]), (True, "96000.00"))
        boq.offer_submit(offer["id"])
        ids = self.ids(version)
        with self.assertRaises(Invalid) as caught:
            boq.offer_revise(offer["id"], [{"line": ids[trench], "rate": "3000"}, {"line": ids[rock], "rate": "80001"}])
        self.assertEqual(caught.exception.fields, {"lines": "boq_rate_only_higher"})
        lower = boq.offer_revise(offer["id"], [{"line": ids[trench], "rate": "3000"},
                                               {"line": ids[rock], "rate": "70000"}])
        self.assertEqual(lower["total"], "72000.00")
        # doing some of it is work beyond the bill, valued at the agreed rate once somebody says so
        started = boq.measure(self.ctx, version["bill"], offer_id=lower["id"])
        done = boq.measure_set(self.ctx, started["id"], {ids[rock]: "2"})
        self.assertEqual((done["value"], done["over"]), ("140000.00", ["2"]))
        self.conflict("boq_over_measured", boq.measure_finish, self.ctx, started["id"])
        self.assertEqual(boq.measure_finish(self.ctx, started["id"], allow_over=True)["status"], "final")

    def test_work_is_measured_to_date_and_valued_at_the_accepted_rates(self):
        bill = self.bill()
        version = self.frozen(bill)
        ids = self.ids(version)
        offer = boq.offer_submit(self.offer(version, FULL)["id"])
        one = boq.measure(self.ctx, bill["id"], offer_id=offer["id"])
        self.conflict("boq_measurement_open", boq.measure, self.ctx, bill["id"], offer_id=offer["id"])
        boq.measure_set(self.ctx, one["id"], {ids["Excavate trenches"]: "60"})
        one = boq.measure_finish(self.ctx, one["id"])
        self.assertEqual((one["number"], one["value"], one["this_time"]), (1, "240000.00", "240000.00"))
        two = boq.measure(self.ctx, bill["id"], offer_id=offer["id"])
        self.assertEqual((two["value"], two["this_time"]), ("240000.00", "0.00"))
        two = boq.measure_set(self.ctx, two["id"], {ids["Concrete"]: "2"})
        self.assertEqual((two["value"], two["this_time"]), ("860000.00", "620000.00"))
        boq.measure_finish(self.ctx, two["id"])
        three = boq.measure(self.ctx, bill["id"], offer_id=offer["id"])  # a correction may go down
        three = boq.measure_set(self.ctx, three["id"], {ids["Excavate trenches"]: "50", ids["Concrete"]: "0"})
        self.assertEqual((three["value"], three["this_time"]), ("200000.00", "-660000.00"))
        self.conflict("boq_measurement_final", boq.measure_set, self.ctx, two["id"], {})

    def test_measuring_beyond_the_bill_needs_a_word(self):
        bill = self.bill()
        ids = self.ids(self.frozen(bill))
        m = str(self.op("boq.measurement.start", {"bill": str(bill["id"])})["id"])
        shown = self.op("boq.measurement.set", {"id": m, "quantities": {ids["Concrete"]: "13"}})
        self.assertEqual(shown["over"], ["1.2"])
        self.assertTrue(self.refused("boq_over_measured", "boq.measurement.finish", {"id": m}).endswith(": 1.2"))
        self.assertEqual(self.op("boq.measurement.finish", {"id": m, "allow_over": True})["value"], "3900000.00")
        again = str(self.op("boq.measurement.start", {"bill": str(bill["id"])})["id"])
        self.wrong({"quantities": "invalid_boq_measurement"}, "boq.measurement.set",
                   {"id": again, "quantities": {ids["Walls"]: "1"}})

    def test_later_versions_keep_measured_lines_and_price_added_ones(self):
        bill = self.bill()
        b, version = str(bill["id"]), self.frozen(bill)
        ids = self.ids(version)
        offer = boq.offer_submit(self.offer(version, {"Excavate trenches": "4000"})["id"], partial=True)
        one = boq.measure(self.ctx, bill["id"], offer_id=offer["id"])
        self.conflict("boq_no_rate", boq.measure_set, self.ctx, one["id"],
                      {ids["Concrete"]: "1"})  # left out of the offer: the estimate is not a price
        boq.measure_set(self.ctx, one["id"], {ids["Excavate trenches"]: "10"})
        boq.measure_finish(self.ctx, one["id"])
        added = self.op("boq.line.add", {"bill": b, "title": "Drain", "unit": "m", "quantity": "20", "rate": "700"})
        self.frozen(bill, "Variation 1")
        two = boq.measure(self.ctx, bill["id"], offer_id=offer["id"])
        two = boq.measure_set(self.ctx, two["id"], {str(added["line"]["id"]): "20"})
        self.assertEqual(two["value"], "54000.00")  # 10 x 4000 at the offer's rate + 20 x 700 at the variation's
        boq.measure_finish(self.ctx, two["id"])
        self.op("boq.line.remove", {"bill": b, "id": ids["Excavate trenches"]})
        self.frozen(bill)
        self.conflict("boq_measured_line_removed", boq.measure, self.ctx, bill["id"], offer_id=offer["id"])

    def test_a_version_is_priced_at_the_rates_agreed_and_measured_when_it_is_not_the_latest(self):
        bill = self.bill()
        b, version = str(bill["id"]), self.frozen(bill)
        ids = self.ids(version)
        offer = boq.offer_submit(self.offer(version, FULL)["id"])
        self.assertEqual(boq.priced(version["id"], offer["id"])["total"], offer["total"])
        self.op("boq.line.add", {"bill": b, "title": "Drain", "unit": "m", "quantity": "20", "rate": "700"})
        newer = self.frozen(bill, "Not agreed yet")
        self.assertEqual(Decimal(boq.priced(newer["id"], offer["id"])["total"]) - Decimal(offer["total"]), 14000)
        one = boq.measure(self.ctx, bill["id"], offer_id=offer["id"], version_id=version["id"])
        self.assertEqual(str(one["version"]), str(version["id"]))
        boq.measure_set(self.ctx, one["id"], {ids["Concrete"]: "1"})
        for operation in ("set", "finish", "remove"):  # only the package with the contract changes it
            self.refused("boq_measured_elsewhere", f"boq.measurement.{operation}", {"id": str(one["id"])})
        self.op("boq.line.remove", {"bill": b, "id": ids["Concrete"]})
        self.conflict("boq_measured_line_removed", boq.may_follow, self.frozen(bill)["id"], offer["id"])
        boq.measure_remove(self.ctx, one["id"])
        self.assertEqual(boq.measure(self.ctx, bill["id"], offer_id=offer["id"])["number"], 1)

    def test_an_offer_for_another_bill_cannot_value_this_one(self):
        mine, other = self.bill(), self.bill()
        self.frozen(mine)
        offer = boq.offer_submit(self.offer(self.frozen(other), FULL)["id"])
        self.conflict("boq_offer_other_bill", boq.measure, self.ctx, mine["id"], offer_id=offer["id"])

    def test_other_packages_find_a_bill_by_what_it_is_about(self):
        made = boq.create(self.ctx, {"title": "T"}, subject_type="tender.tender", subject_id=7)
        self.assertEqual([x["id"] for x in boq.about(self.ctx, "tender.tender", 7)], [made["id"]])
        self.assertEqual(boq.about(self.context(self.directory.add()), "tender.tender", 7), [])
