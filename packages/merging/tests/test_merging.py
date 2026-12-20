"""Merging real branches of real repositories."""
import random
import threading
from contextlib import ExitStack
from uuid import uuid4

from django.db import connection, transaction
from django.test import TransactionTestCase
from django.utils import timezone

from siliconie.kernel import (ActorRef, Conflict, ContainerRef, Forbidden, Invalid, NotFound, TypeSpec, new_id,
                              deliver, registry, types)
from siliconie.kernel.context import Context
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.merging.interface import api as merging
from siliconie.merging.interface.manage import MERGE, PREVIEW
from siliconie.merging.models import Picked
from siliconie.versions.domain.errors import Rejected
from siliconie.versions.infrastructure.documents import Document
from siliconie.versions.interface import api as versions
from siliconie.versions.interface.api import Field, ItemType, Kind

V = ["versions.read", "versions.write", "versions.manage"]


class Course(Kind):
    type = "test.course"
    label = "Course"
    managed = True
    items = (ItemType("unit", under=("",), body=False),
             ItemType("lesson", under=("unit",), fields=(
                 Field("minutes", "number", required=True), Field("tags", "text", many=True))))

    def clean(self, item_type, title, body, fields):
        if len(fields.get("tags", ())) > 3:
            raise Rejected("fields.tags", "too_many")
        return title, body, fields


class Layers(LayerTests):
    package = "siliconie.merging"


class Attacks(AttackTests):
    packages = ["merging"]


class MergingTestCase(KernelTestCase):
    def setUp(self):
        super().setUp()
        stack = ExitStack()
        stack.enter_context(types.use("test", TypeSpec("test.course", extends="versions.repository")))
        stack.enter_context(registry.use("versions.kind", Course(), Document()))
        self.addCleanup(stack.close)
        self.place = self.directory.add()
        self.token, self.boss = self.staff([*V, PREVIEW, MERGE])
        self.ctx = self.context(self.place)

    def staff(self, permissions, place=None):
        token, actor = self.auth.issue()
        for p in permissions:
            self.grants.grant(actor, p, place or self.place)
        return token, actor

    def context(self, place):
        return Context(actor=self.boss, container=place, request_id=new_id(), now=timezone.now())

    def op(self, operation, data=None, token=None, place=None):
        return self.call(operation, data, token=token or self.token, container=place or self.place).data

    def refused(self, code, fn, *args, **more):
        with self.assertRaises(Conflict) as caught:
            fn(*args, **more)
        self.assertEqual(caught.exception.code, code)

    def wrong(self, fields, fn, *args, **more):
        with self.assertRaises(Invalid) as caught:
            fn(*args, **more)
        self.assertEqual(caught.exception.fields, fields)

    def save(self, branch, *changes):
        seen = versions.branch(self.ctx, self.repo, branch)["head"]
        return versions.save(self.ctx, self.repo, list(changes), branch=branch, seen=seen)

    def filled(self, titles="ABCD"):
        """Sections A to D, and a branch from there."""
        self.repo = versions.create(self.ctx, "versions.document", "Handbook")["id"]
        self.ids = self.save(None, *({"op": "add", "type": "section", "title": x, "body": f"{x}1\n{x}2\n{x}3",
                                      "ref": x} for x in titles))["added"]
        self.side = self.branch("side")
        return self.ids

    def branch(self, name, at=None):
        return versions.branch_start(self.ctx, self.repo, name, at=at)["id"]

    def edit(self, branch, item, **new):
        return self.save(branch, {"op": "update", "item": self.ids.get(item, item), **new})

    def heads(self, source, target=None):
        return {"source_seen": versions.branch(self.ctx, self.repo, source)["head"],
                "target_seen": versions.branch(self.ctx, self.repo, target)["head"]}

    def preview(self, source=None, target=None, **more):
        return merging.preview(self.ctx, self.repo, source or self.side, target, **more)

    def merge(self, source=None, target=None, **more):
        source = source or self.side
        return merging.merge(self.ctx, self.repo, source, target, **{**self.heads(source, target), **more})

    def titles(self, at=None):
        return [x["title"] for x in versions.tree(self.ctx, self.repo, at)["items"]]

    def body(self, item, at=None):
        tree = versions.tree(self.ctx, self.repo, at)["items"]
        content = next(x["content"] for x in tree if x["id"] == self.ids[item])
        return versions.contents(self.ctx, self.repo, [content])[content]["body"]


class Merging(MergingTestCase):
    def test_a_tree_from_another_repository_comes_in_with_its_items(self):
        self.filled("A")
        new, under = new_id(), new_id()
        content = versions.tree(self.ctx, self.repo)["items"][0]["content"]
        said = {"title": "New", "body": "", "fields": {}}
        nodes = [{"id": self.ids["A"], "parent": None, "content": content},
                 {"id": new, "type": "section", "parent": None, "content": said},
                 {"id": under, "type": "section", "parent": new, "content": {**said, "title": "Under"}}]
        self.assertEqual(versions.put(self.ctx, self.repo, nodes, branch=self.side, copied=True)["how"], "copy")
        self.assertEqual(self.titles(self.side), ["A", "New", "Under"])
        self.merge()
        self.assertEqual(self.titles(), ["A", "New", "Under"])
        bad = {"id": new_id(), "parent": None, "content": said}
        for wrong in (bad, {**bad, "type": "chapter"}):  # a new item says what it is
            with self.assertRaises(Invalid):
                versions.put(self.ctx, self.repo, [*nodes[:1], wrong], branch=self.side, copied=True)

    def test_what_holds_what_and_picking_some_changes(self):
        self.filled()
        base = versions.branch(self.ctx, self.repo)["head"]
        self.edit(self.side, "A", title="Apple")
        self.edit(self.side, "B", title="Banana")
        side = versions.branch(self.ctx, self.repo, self.side)["head"]
        self.assertTrue(merging.holds(self.ctx, self.repo, base, side))
        self.assertTrue(merging.holds(self.ctx, self.repo, side, side))
        self.assertFalse(merging.holds(self.ctx, self.repo, side, base))
        nodes = merging.pick(self.ctx, self.repo, base, side, [self.ids["B"]])
        said = versions.contents(self.ctx, self.repo, [x["content"] for x in nodes])
        self.assertEqual([(x["type"], said[x["content"]]["title"]) for x in nodes],
                         [("section", x) for x in ("A", "Banana", "C", "D")])
        self.wrong({"items": "merging_not_changed"}, merging.pick, self.ctx, self.repo, base, side, [self.ids["C"]])
        self.merge()
        self.assertTrue(merging.holds(self.ctx, self.repo, side, versions.branch(self.ctx, self.repo)["head"]))

    def test_work_on_both_branches_comes_together_in_one_revision(self):
        self.filled()
        self.edit(None, "A", body="A1\nA2\nmain")
        self.edit(self.side, "A", title="Apple", body="side\nA2\nA3")
        self.save(self.side, {"op": "remove", "item": self.ids["B"]},
                  {"op": "move", "item": self.ids["D"], "after": None},
                  {"op": "add", "type": "section", "title": "E"})
        found = self.preview()
        self.assertEqual((found["open"], found["partial"], found["conflicts"]), (0, False, []))
        self.assertEqual({x["title"]: x["how"] for x in found["items"]},
                         {"D": ["moved"], "Apple": ["edited"], "B": ["removed"], "E": ["added"]})
        head = versions.branch(self.ctx, self.repo, self.side)["head"]
        before = versions.repository(self.ctx, self.repo)["revisions"]
        made = self.merge(message="Bring it in")
        self.assertEqual((made["how"], made["merged"], made["message"], made["number"]),
                         ("merge", head, "Bring it in", before + 1))
        self.assertEqual(made["counts"], {"added": 1, "edited": 1, "moved": 1, "removed": 1})
        self.assertEqual((self.titles(), self.body("A")), (["D", "Apple", "C", "E"], "side\nA2\nmain"))
        self.refused("merging_nothing_new", self.preview)
        self.assertEqual(self.titles(self.side), ["D", "Apple", "C", "E"])
        self.merge(None or versions.repository(self.ctx, self.repo)["main"], self.side)  # and the other way
        self.assertEqual(self.body("A", self.side), "side\nA2\nmain")

    def test_conflicts_are_settled_part_by_part(self):
        self.filled()
        self.edit(None, "A", title="Main", body="A1\nmain\nA3")
        self.edit(self.side, "A", title="Side", body="A1\nside\nA3")
        self.edit(self.side, "B", title="Bee")
        found = self.preview()
        self.assertEqual([(x["part"], x["take"]) for x in found["conflicts"]], [("title", ""), ("body", "")])
        self.assertEqual(found["conflicts"][1]["clashes"], [{"old": ["A2"], "target": ["main"], "source": ["side"]}])
        a = str(self.ids["A"])
        self.refused("merging_unsettled", self.merge)
        one = [{"item": a, "part": "title", "take": "source"}]
        self.assertEqual(self.preview(settled=one)["open"], 1)
        self.refused("merging_unsettled", self.merge, settled=one)
        both = [*one, {"item": a, "part": "body", "take": "both"}]
        shown = merging.preview_item(self.ctx, self.repo, self.ids["A"], self.side, settled=both)
        self.assertEqual((shown["title"], shown["body"]), ("Side", "A1\nmain\nside\nA3"))
        self.assertEqual(versions.repository(self.ctx, self.repo)["revisions"], 4)  # looking saves nothing
        self.merge(settled=both)
        self.assertEqual((self.titles(), self.body("A")), (["Side", "Bee", "C", "D"], "A1\nmain\nside\nA3"))

    def test_words_of_your_own(self):
        self.filled()
        self.edit(None, "A", title="Main")
        self.edit(self.side, "A", title="Side")
        a = str(self.ids["A"])
        for bad in ("x", {"item": a, "part": "title", "take": "both"}, {"item": a, "part": "title", "take": "value"},
                    {"item": a, "part": "title", "take": "mine"}, {"item": a, "take": "source"}):
            with self.assertRaises(Invalid):
                self.merge(settled=[bad])
        with self.assertRaises(Invalid):  # what is saved is checked like any other text
            self.merge(settled=[{"item": a, "part": "title", "take": "value", "value": "x" * 100_000}])
        self.merge(settled=[{"item": a, "part": "title", "take": "value", "value": "Both"}])
        self.assertEqual(self.titles()[0], "Both")

    def test_what_is_not_taken_is_still_there_next_time(self):
        ids = self.filled()
        for x in "AB":
            self.edit(self.side, x, title=f"{x} side")
        self.save(self.side, {"op": "remove", "item": ids["C"]})
        made = self.merge(items=[str(ids["A"])])
        self.assertIsNone(made["merged"])
        self.assertEqual(self.titles(), ["A side", "B", "C", "D"])
        self.edit(None, "A", title="A after")  # changed again here, and no conflict: it was taken already
        left = self.preview()
        self.assertEqual(({x["title"]: x["how"] for x in left["items"]}, left["open"]),
                         ({"B side": ["edited"], "C": ["removed"]}, 0))
        self.merge(items=[ids["C"]])
        self.edit(self.side, "A", title="A side 2")  # and changed again there: now it is one
        self.assertEqual([x["part"] for x in self.preview()["conflicts"]], ["title"])
        self.merge(settled=[{"item": ids["A"], "part": "title", "take": "target"}])
        self.assertEqual(self.titles(), ["A after", "B side", "D"])
        self.refused("merging_nothing_new", self.preview)

    def test_every_piece_taken_one_at_a_time_ends_as_merged(self):
        self.filled("AB")
        for x in "AB":
            self.edit(self.side, x, title=f"{x} side")
        self.merge(items=[self.ids["A"]])
        self.edit(None, "B", title="B side")  # somebody typed the last one by hand
        self.assertEqual(self.preview()["items"], [])
        self.assertEqual(self.merge()["how"], "merge")
        self.refused("merging_nothing_new", self.preview)

    def test_some_items_bring_what_they_need(self):
        ids = self.filled()
        made = self.save(self.side, {"op": "add", "type": "section", "title": "New", "ref": "n"},
                         {"op": "add", "type": "section", "title": "In it", "parent": "n", "ref": "i"},
                         {"op": "update", "item": ids["A"], "title": "Other"})["added"]
        found = self.preview(items=[made["i"]])
        self.assertEqual((found["also"], found["partial"]), ([made["n"]], True))
        self.merge(items=[made["i"]])
        self.assertEqual(self.titles(), ["A", "B", "C", "D", "New", "In it"])
        self.wrong({"items": "merging_not_changed"}, self.preview, items=[ids["B"]])
        self.wrong({"items": "merging_not_changed"}, self.preview, items=[])

    def test_two_branches_that_took_each_other_in(self):
        """Both are then the newest common ones; neither alone would do."""
        self.filled()
        main = versions.repository(self.ctx, self.repo)["main"]
        self.edit(None, "A", title="A main")
        self.edit(self.side, "B", title="B side")
        old_main, old_side = self.branch("m", main), self.branch("s", self.side)
        self.merge(old_side, main)
        self.merge(old_main, self.side)
        self.edit(main, "A", title="A last")
        self.edit(self.side, "B", title="B last")
        self.assertEqual(self.preview()["open"], 0)
        self.merge()
        self.assertEqual(self.titles(), ["A last", "B last", "C", "D"])

    def test_a_branch_that_moved_on_is_looked_at_again(self):
        self.filled()
        self.edit(self.side, "A", title="Side")
        seen = self.heads(self.side)
        self.edit(self.side, "B", title="Later")
        self.refused("merging_moved_on", self.merge, **seen)
        seen = self.heads(self.side)
        self.edit(None, "C", title="Later")
        self.refused("merging_moved_on", self.merge, **seen)

    def test_branches_that_cannot_be_merged(self):
        self.filled()
        self.refused("merging_nothing_new", self.preview)
        self.wrong({"source": "merging_same_branch"}, self.preview, self.side, self.side)
        with self.assertRaises(NotFound):
            self.preview(uuid4())
        self.edit(self.side, "A", title="Side")
        main = versions.repository(self.ctx, self.repo)["main"]
        versions.branch_change(self.ctx, self.repo, main, protected=True)
        self.refused("versions_branch_protected", self.merge, manager=False)
        self.merge()

    def test_a_kinds_rules_hold_for_what_was_merged(self):
        self.repo = versions.create(self.ctx, "test.course", "Course")["id"]
        self.ids = self.save(None, {"op": "add", "type": "unit", "title": "U", "ref": "u"},
                             {"op": "add", "type": "lesson", "title": "L", "parent": "u", "ref": "l",
                              "fields": {"minutes": 5, "tags": ["a"]}})["added"]
        self.side = self.branch("side")
        self.edit(None, "l", fields={"minutes": 5, "tags": ["a", "b"]})
        self.edit(self.side, "l", fields={"minutes": 5, "tags": ["a", "c", "d"]})
        with self.assertRaises(Invalid) as caught:
            self.merge()
        self.assertEqual(caught.exception.fields, {f"items.{self.ids['l']}.fields.tags": "too_many"})
        self.save(self.side, {"op": "update", "item": self.ids["l"], "fields": {"minutes": 7, "tags": ["a", "c"]}})
        self.merge()
        shown = versions.tree(self.ctx, self.repo)["items"][1]["content"]
        self.assertEqual(versions.contents(self.ctx, self.repo, [shown])[shown]["fields"],
                         {"minutes": "7", "tags": ["a", "b", "c"]})
        with self.assertRaises(NotFound):  # its own package manages it
            self.op("merging.preview", {"repository": str(self.repo), "source": str(self.side)})

    def test_what_a_preview_says_is_what_merging_does(self):
        for seed in range(25):
            rng = random.Random(seed)
            self.filled("ABCDEFGH")
            main = versions.repository(self.ctx, self.repo)["main"]
            for step in range(6):
                branch = rng.choice([main, self.side])
                tree = versions.tree(self.ctx, self.repo, branch)["items"]
                item = rng.choice(tree)["id"]
                what = rng.choice(["add", "update", "move", "remove"])
                try:
                    self.save(branch, {"add": {"op": "add", "type": "section", "title": f"N{step}", "parent": item},
                                       "update": {"op": "update", "item": item, "title": f"T{step}"},
                                       "move": {"op": "move", "item": item, "parent": rng.choice(tree)["id"]},
                                       "remove": {"op": "remove", "item": item}}[what])
                except (Invalid, Conflict):
                    continue
                if step == 2:
                    self.try_merge(rng, some=True)
            self.try_merge(rng)

    def try_merge(self, rng, some=False):
        try:
            found = self.preview()
        except Conflict as exc:
            self.assertEqual(exc.code, "merging_nothing_new")
            return
        items = [rng.choice(found["items"])["id"]] if some and found["items"] else None
        settled = []
        try:
            found = self.preview(items=items)
        except Invalid:  # changed only to make room for another
            return
        while found["open"]:
            settled += [{"item": c["item"], "part": c["part"], "take": rng.choice(["target", "source", "old"])}
                        for c in found["conflicts"] if not c["take"]]
            found = self.preview(items=items, settled=settled)
        if found["partial"] and not found["items"]:
            return
        made = self.merge(items=items, settled=settled)
        told = {x["id"] for x in found["items"]}
        done = versions.tree(self.ctx, self.repo, made["id"])["items"]
        was = versions.tree(self.ctx, self.repo, made["parent"])["items"]
        differ = {x["id"] for x in done} ^ {x["id"] for x in was}
        before = {x["id"]: (x["title"], x["parent"]) for x in was}
        differ |= {x["id"] for x in done if x["id"] in before and before[x["id"]] != (x["title"], x["parent"])}
        self.assertLessEqual(differ, told)
        self.assertEqual(sum(made["counts"].values()), sum(len(x["how"]) for x in found["items"]))


class Asking(MergingTestCase):
    def ask(self, **more):
        return {"repository": str(self.repo), "source": str(self.side), **more}

    def test_staff_look_and_merge(self):
        self.filled()
        self.edit(self.side, "A", title="Side")
        found = self.op("merging.preview", self.ask())
        self.assertEqual(found["items"][0]["title"], "Side")
        shown = self.op("merging.item.show", self.ask(item=str(self.ids["A"])))["item"]
        self.assertEqual(shown["title"], "Side")
        made = self.op("merging.merge", self.ask(source_seen=str(found["source"]["head"]),
                                                 target_seen=str(found["target"]["head"])))["revision"]
        self.assertEqual((made["how"], self.titles()[0]), ("merge", "Side"))

    def test_who_may(self):
        self.filled()
        self.edit(self.side, "A", title="Side")
        ask = self.ask(**{k: str(v) for k, v in self.heads(self.side).items()})
        looker, _ = self.staff([PREVIEW])
        self.op("merging.preview", self.ask(), looker)
        with self.assertRaises(Forbidden):
            self.op("merging.merge", ask, looker)
        main = versions.repository(self.ctx, self.repo)["main"]
        versions.branch_change(self.ctx, self.repo, main, protected=True)
        merger, _ = self.staff([PREVIEW, MERGE])
        self.refused("versions_branch_protected", self.op, "merging.merge", ask, merger)
        self.op("merging.merge", ask)

    def test_another_place_sees_nothing(self):
        self.filled()
        self.edit(self.side, "A", title="Side")
        other = self.directory.add()
        token, _ = self.staff([*V, PREVIEW, MERGE], other)
        heads = {k: str(v) for k, v in self.heads(self.side).items()}
        for op, more in (("preview", {}), ("item.show", {"item": str(self.ids["A"])}), ("merge", heads)):
            with self.assertRaises(NotFound):
                self.op(f"merging.{op}", self.ask(**more), token, other)

    def test_a_repository_removed_for_good_leaves_nothing_here(self):
        self.filled()
        for x in "AB":
            self.edit(self.side, x, title=f"{x} side")
        self.merge(items=[self.ids["A"]])
        self.assertEqual(Picked.objects.count(), 1)
        versions.archive(self.ctx, self.repo)
        versions.remove(self.ctx, self.repo)
        while deliver():
            pass
        self.assertEqual(Picked.objects.count(), 0)


class AtOnce(TransactionTestCase):
    def test_two_people_merge_at_the_same_moment(self):
        key = uuid4()
        place = ContainerRef(id=key, kind="organisation", path=(key,), boundary=key)
        ctx = Context(actor=ActorRef(uuid4(), "person"), container=place, request_id=new_id(), now=timezone.now())
        with transaction.atomic():
            repo = versions.create(ctx, "versions.document", "Handbook")["id"]
            first = versions.save(ctx, repo, [{"op": "add", "type": "section", "title": x, "ref": x} for x in "AB"])
            side = versions.branch_start(ctx, repo, "side")["id"]
            head = first["revision"]["id"]
            source = versions.save(ctx, repo, [{"op": "update", "item": x, "title": "New"}
                                               for x in first["added"].values()], branch=side, seen=head)
        seen = {"source_seen": source["revision"]["id"], "target_seen": head}
        barrier, out = threading.Barrier(4), []

        def run(n):
            try:
                barrier.wait(10)
                with transaction.atomic():
                    merging.merge(ctx, repo, side, items=[first["added"]["A"]] if n % 2 else None, **seen)
                out.append("merged")
            except Conflict as exc:
                out.append("refused" if exc.code in ("versions_out_of_date", "merging_moved_on"
                                                     ) else exc.code)
            except Exception as exc:
                out.append(repr(exc))
            finally:
                connection.close()

        threads = [threading.Thread(target=run, args=(n,)) for n in range(4)]
        for x in threads:
            x.start()
        for x in threads:
            x.join(30)
        self.assertEqual(sorted(out), ["merged", *["refused"] * 3])
        self.assertEqual(versions.repository(ctx, repo)["revisions"], 3)
