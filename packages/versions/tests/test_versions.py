import random
import threading
from contextlib import ExitStack
from uuid import UUID, uuid4

from django.db import connection, transaction
from django.test import SimpleTestCase, TransactionTestCase
from django.utils import timezone

from siliconie.kernel import (ActorRef, Conflict, ContainerRef, Forbidden, Invalid, NotFound, TypeSpec, new_id, plugin,
                              registry, types)
from siliconie.kernel.context import Context
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.storage.interface.providers import Provider
from siliconie.storage.models import File
from siliconie.versions.application import erasing
from siliconie.versions.domain import content as c
from siliconie.versions.domain import tree as t
from siliconie.versions.domain.entities import Entry
from siliconie.versions.domain.errors import Rejected
from siliconie.versions.infrastructure.documents import Document
from siliconie.versions.interface import api as versions
from siliconie.versions.interface.api import Field, ItemType, Kind
from siliconie.versions.interface.manage import MANAGE, PERMISSIONS, READ, WRITE
from siliconie.versions.models import Content, Item, Revision


class Course(Kind):
    """Units of lessons, kept by its own package."""

    type = "test.course"
    label = "Course"
    managed = True
    items = (ItemType("unit", under=("",), body=False),
             ItemType("lesson", under=("unit",), fields=(
                 Field("minutes", c.NUMBER, required=True), Field("level", c.CHOICE, options=("easy", "hard")),
                 Field("tags", c.TEXT, many=True, most=10), Field("free", c.YES_NO), Field("from", c.DATE))))

    def clean(self, item_type, title, body, fields):
        if "secret" in body:
            raise Rejected("body", "invalid")
        return title, body.upper(), fields


@plugin("memory", default=True)
class Memory(Provider):
    """Says it keeps every file."""

    label = "Memory"

    def ready(self, ctx):
        return True

    def size(self, ctx, key):
        return 9

    def delete(self, ctx, key):
        pass


class Layers(LayerTests):
    package = "siliconie.versions"


class Attacks(AttackTests):
    packages = ["versions"]


# -- rules ----------------------------------------------------------------------------------------------------------
class Trees(SimpleTestCase):
    def grown(self, rng, size=40):
        tree = t.Tree()
        for _ in range(size):
            parent = rng.choice([None, *tree.entries])
            tree.insert(uuid4(), uuid4(), parent, rng.randint(0, len(tree.children(parent))))
        return tree

    def test_one_item_put_anywhere_changes_only_itself(self):
        tree = t.Tree()
        for _ in range(50):
            tree.insert(uuid4(), uuid4(), None)
        for index in (0, 25, 49, None):
            changed = t.Tree(tree.entries)
            item = changed.children(None)[10]
            changed.move(item, None, index)
            self.assertEqual(set(t.difference(tree.entries, changed.entries)), {item})
            self.assertEqual(t.compare(tree, changed), {item: ["moved"]})

    def test_a_used_up_gap_is_numbered_afresh(self):
        tree = t.Tree()
        first, last = uuid4(), uuid4()
        tree.insert(first, uuid4(), None)
        tree.insert(last, uuid4(), None)
        wanted = [first]
        for _ in range(60):  # always right before the last
            item = uuid4()
            tree.insert(item, uuid4(), None, len(tree.children(None)) - 1)
            wanted.append(item)
        self.assertEqual(tree.children(None), [*wanted, last])
        self.assertEqual(t.Tree(tree.entries).children(None), [*wanted, last])

    def test_random_changes_agree_with_plain_lists(self):
        for seed in range(30):
            rng = random.Random(seed)
            tree = self.grown(rng)
            plain = {p: tree.children(p) for p in [None, *tree.entries]}
            for _ in range(60):
                item = rng.choice(list(tree.entries))
                if rng.random() < 0.15 and len(tree) > 5:
                    parent, kids = tree.entries[item].parent, plain[item]
                    at = plain[parent].index(item)
                    plain[parent][at:at + 1] = kids
                    del plain[item]
                    tree.lift(item)
                    continue
                parent = rng.choice([None, *tree.entries])
                if parent is not None and tree.inside(parent, item):
                    with self.assertRaises(Rejected):
                        tree.move(item, parent)
                    continue
                plain[tree.entries[item].parent].remove(item)
                index = rng.randint(0, len(plain[parent]))
                plain[parent].insert(index, item)
                tree.move(item, parent, index)
            again = t.Tree(tree.entries)
            self.assertEqual({p: again.children(p) for p in plain}, plain)
            self.assertEqual(len(list(again.walk())), len(tree))

    def test_packing_gives_the_same_tree_back(self):
        rng = random.Random(1)
        old, new = self.grown(rng), self.grown(rng)
        self.assertEqual(t.apply(old.entries, t.difference(old.entries, new.entries)), new.entries)

    def test_equal_trees_have_equal_hashes_whatever_their_ranks(self):
        a, b, x, y = uuid4(), uuid4(), uuid4(), uuid4()
        one = t.Tree({a: Entry(x, None, 0), b: Entry(y, None, 9)})
        self.assertEqual(one.hash(), t.Tree({b: Entry(y, None, 2), a: Entry(x, None, -5)}).hash())
        self.assertNotEqual(one.hash(), t.Tree({a: Entry(x, None, 9), b: Entry(y, None, 0)}).hash())

    def test_compare_tells_the_fewest_moves(self):
        ids = [uuid4() for _ in range(6)]
        old = t.Tree({i: Entry(i, None, n) for n, i in enumerate(ids)})
        order = [ids[5], *ids[:5]]
        new = t.Tree({i: Entry(i, None, n) for n, i in enumerate(order)})
        self.assertEqual(t.compare(old, new), {ids[5]: ["moved"]})


class Contents(SimpleTestCase):
    type = Course.items[1]

    def test_values_are_kept_one_way_or_refused(self):
        self.assertEqual(c.fields(self.type, {"minutes": "12.50", "level": "hard", "tags": ["a", "a", "b"],
                                              "free": False, "from": "2026-01-31"}),
                         {"minutes": "12.5", "level": "hard", "tags": ["a", "b"], "free": False,
                          "from": "2026-01-31"})
        self.assertEqual(c.fields(self.type, {"minutes": 100, "level": None, "tags": []}), {"minutes": "100"})
        self.assertEqual(c.fields(self.type, {"minutes": 0})["minutes"], "0")
        for bad, key in (({}, "minutes"), ({"minutes": "x"}, "minutes"), ({"minutes": True}, "minutes"),
                         ({"minutes": "1e99"}, "minutes"), ({"minutes": "NaN"}, "minutes"),
                         ({"minutes": 1, "level": "odd"}, "level"), ({"minutes": 1, "tags": "a"}, "tags"),
                         ({"minutes": 1, "tags": ["x" * 11]}, "tags"), ({"minutes": 1, "free": "yes"}, "free"),
                         ({"minutes": 1, "from": "31/1/2026"}, "from"), ({"minutes": 1, "other": 1}, "other"),
                         ({"minutes": 1, "tags": ["a\x00"]}, "tags"), ({"minutes": 1, "level": ["easy"]}, "level")):
            with self.subTest(bad), self.assertRaises(Rejected) as caught:
                c.fields(self.type, bad)
            self.assertEqual(caught.exception.field, f"fields.{key}")

    def test_text_the_database_cannot_keep_is_refused(self):
        for bad in ("a\x00b", "a\ud800b", 5, ["a"]):
            with self.subTest(repr(bad)), self.assertRaises(Rejected):
                c.text(bad, "title", 100)
        self.assertEqual(c.text(" a \r\n b ", "title", 100), "a b")

    def rebuilt(self, old, new):
        """Put the parts back on the old text; it must give the new one."""
        a, out, at = old.split("\n") if old else [], [], 0
        for part in c.lines(old, new):
            start = part["old"] - 1
            out += a[at:start]
            self.assertEqual(len(out), part["new"] - 1)
            at = start
            for mark, line in part["lines"]:
                if mark in "=-":
                    self.assertEqual(a[at], line)
                    at += 1
                if mark in "=+":
                    out.append(line)
        return "\n".join(out + a[at:])

    def test_the_parts_of_a_changed_text_lead_from_one_to_the_other(self):
        self.assertEqual(c.lines("a\nb", "a\nb"), [])
        rng = random.Random(3)
        for _ in range(400):
            old = [rng.choice("abcdef") for _ in range(rng.randint(1, 40))]
            new = list(old)
            for _ in range(rng.randint(1, 4)):
                at = rng.randint(0, len(new))
                new[at:at + rng.randint(0, 2)] = [rng.choice("abcxyz") for _ in range(rng.randint(0, 2))]
            old, new = "\n".join(old), "\n".join(new)
            if new:
                self.assertEqual(self.rebuilt(old, new), new)
        long = "\n".join(str(n) for n in range(3000))
        self.assertEqual(self.rebuilt(long, long.replace("1500\n", "changed\n")), long.replace("1500\n", "changed\n"))
        self.assertEqual(len(c.lines(long, long.replace("\n1500\n", "\nchanged\n"))[0]["lines"]), 8)

    def test_very_different_long_texts_are_not_matched_line_by_line(self):
        old, new = "\n".join(["a", "b"] * 2000), "\n".join(["b", "c"] * 2000)
        self.assertEqual(self.rebuilt(old, new), new)


# -- the package ----------------------------------------------------------------------------------------------------
class VersionsTestCase(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.course = Course()
        stack = ExitStack()
        stack.enter_context(types.use("test", TypeSpec("test.course", extends="versions.repository")))
        stack.enter_context(registry.use("versions.kind", self.course, Document()))
        stack.enter_context(registry.use("storage.provider", Memory()))
        self.addCleanup(stack.close)
        self.place = self.directory.add()
        self.token, self.boss = self.staff(PERMISSIONS)
        self.writer_token, self.writer = self.staff([READ, WRITE])
        self.ctx = self.context(self.place)

    def staff(self, permissions, place=None):
        token, actor = self.auth.issue()
        for p in permissions:
            self.grants.grant(actor, p, place or self.place)
        return token, actor

    def context(self, place, actor=None):
        return Context(actor=actor or self.boss, container=place, request_id=new_id(), now=timezone.now())

    def op(self, operation, data=None, token=None, place=None):
        return self.call(f"versions.{operation}", data, token=token or self.token, container=place or self.place).data

    def refused(self, code, operation, data=None, token=None):
        with self.assertRaises(Conflict) as caught:
            self.op(operation, data, token)
        self.assertEqual(caught.exception.code, code)

    def wrong(self, fields, operation, data=None, token=None):
        with self.assertRaises(Invalid) as caught:
            self.op(operation, data, token)
        self.assertEqual(caught.exception.fields, fields)

    def missing(self, operation, data=None, token=None, place=None):
        with self.assertRaises(NotFound):
            self.op(operation, data, token, place)

    def repository(self, title="Handbook"):
        return str(self.op("repository.create", {"title": title})["id"])

    def head(self, repo, branch=None):
        shown = self.op("tree", {"repository": repo, "at": branch})["revision"]
        return str(shown["id"]) if shown else None

    def save(self, repo, *changes, branch=None, token=None, **extra):
        return self.op("save", {"repository": repo, "changes": list(changes), "branch": branch,
                                "seen": self.head(repo, branch), **extra}, token)

    def outline(self, repo, at=None):
        items = self.op("tree", {"repository": repo, "at": at})["items"]
        return ["  " * (i["depth"] - 1) + i["title"] for i in items]

    def filled(self):
        """Safety > (Fire > Exits, Water), Leave."""
        repo = self.repository()
        made = self.save(repo, {"op": "add", "type": "section", "title": "Safety", "body": "Be safe.",
                                "ref": "safety"},
                         {"op": "add", "type": "section", "title": "Fire", "parent": "safety", "ref": "fire"},
                         {"op": "add", "type": "section", "title": "Exits", "parent": "fire", "ref": "exits"},
                         {"op": "add", "type": "section", "title": "Water", "parent": "safety", "ref": "water"},
                         {"op": "add", "type": "section", "title": "Leave", "ref": "leave"})
        return repo, {k: str(v) for k, v in made["added"].items()}, str(made["revision"]["id"])


class Saving(VersionsTestCase):
    def test_changes_are_kept_as_numbered_revisions(self):
        repo, ids, first = self.filled()
        self.assertEqual(self.outline(repo), ["Safety", "  Fire", "    Exits", "  Water", "Leave"])
        made = self.save(repo, {"op": "update", "item": ids["safety"], "body": "Stay safe."},
                         {"op": "move", "item": ids["leave"], "after": None},
                         {"op": "remove", "item": ids["water"]}, message="Tidy up")["revision"]
        self.assertEqual((made["number"], made["message"], made["items"], str(made["parent"])),
                         (2, "Tidy up", 4, first))
        self.assertEqual(made["counts"], {"added": 0, "edited": 1, "moved": 1, "removed": 1})
        self.assertEqual(self.outline(repo), ["Leave", "Safety", "  Fire", "    Exits"])
        self.assertEqual(self.outline(repo, first), ["Safety", "  Fire", "    Exits", "  Water", "Leave"])
        said = self.op("item.show", {"repository": repo, "items": [ids["safety"]], "at": first})["items"][0]
        self.assertEqual((said["content"]["title"], said["content"]["body"]), ("Safety", "Be safe."))

    def test_a_save_on_top_of_somebody_elses_is_refused(self):
        repo, ids, first = self.filled()
        change = {"op": "update", "item": ids["fire"], "title": "Fires"}
        self.save(repo, change)
        self.refused("versions_out_of_date", "save", {"repository": repo, "changes": [change], "seen": first})
        self.refused("versions_out_of_date", "save", {"repository": repo, "changes": [change], "seen": None})
        self.refused("versions_out_of_date", "restore", {"repository": repo, "revision": first, "seen": first})
        self.wrong({"seen": "required"}, "save", {"repository": repo, "changes": [change]})

    def test_nothing_changed_is_not_a_revision(self):
        repo, ids, _ = self.filled()
        seen = self.head(repo)
        for changes in ([{"op": "update", "item": ids["fire"], "title": " Fire "}],
                        [{"op": "move", "item": ids["leave"]}],
                        [{"op": "add", "type": "section", "title": "X", "ref": "x"}, {"op": "remove", "item": "x"}]):
            self.refused("versions_nothing_changed", "save", {"repository": repo, "changes": changes, "seen": seen})
        self.assertEqual(Item.objects.count(), 5)

    def test_the_same_text_again_is_the_same_content(self):
        repo, ids, _ = self.filled()
        fire = ids["fire"]

        def content():
            return self.op("item.show", {"repository": repo, "items": [fire]})["items"][0]["content"]["id"]

        was, kept = content(), Content.objects.count()
        self.save(repo, {"op": "update", "item": fire, "title": "Fires"})
        self.assertNotEqual(content(), was)
        self.save(repo, {"op": "update", "item": fire, "title": "Fire"})
        self.assertEqual((content(), Content.objects.count()), (was, kept + 1))

    def test_removing_with_items_below_says_what_becomes_of_them(self):
        repo, ids, first = self.filled()
        safety = ids["safety"]
        self.wrong({"changes.1.children": "versions_has_children"}, "save",
                   {"repository": repo, "changes": [{"op": "remove", "item": safety}], "seen": first})
        self.save(repo, {"op": "remove", "item": safety, "children": "keep"})
        self.assertEqual(self.outline(repo), ["Fire", "  Exits", "Water", "Leave"])
        self.save(repo, {"op": "remove", "item": ids["fire"], "children": "remove"})
        self.assertEqual(self.outline(repo), ["Water", "Leave"])

    def test_a_removed_item_comes_back_where_it_was_with_what_was_under_it(self):
        repo, ids, first = self.filled()
        self.save(repo, {"op": "remove", "item": ids["fire"], "children": "remove"})
        self.save(repo, {"op": "restore", "item": ids["fire"], "revision": first})
        self.assertEqual(self.outline(repo), self.outline(repo, first))
        self.save(repo, {"op": "update", "item": ids["safety"], "body": "Other"})
        self.save(repo, {"op": "restore", "item": ids["safety"], "revision": first})
        self.assertEqual(self.op("compare", {"repository": repo, "old": first})["items"], [])
        later = self.save(repo, {"op": "add", "type": "section", "title": "New", "ref": "n"})["added"]["n"]
        self.wrong({"changes.1.item": "versions_not_there_then"}, "save", {
            "repository": repo, "seen": self.head(repo),
            "changes": [{"op": "restore", "item": str(later), "revision": first}]})

    def test_going_back_keeps_what_came_between(self):
        repo, ids, first = self.filled()
        self.save(repo, {"op": "remove", "item": ids["leave"]})
        made = self.op("restore", {"repository": repo, "revision": first, "seen": self.head(repo)})["revision"]
        self.assertEqual((made["number"], made["how"]), (3, "restore"))
        self.assertEqual(self.outline(repo), self.outline(repo, first))
        self.assertEqual([r["number"] for r in self.op("history", {"repository": repo})["items"]], [3, 2, 1])
        self.refused("versions_nothing_changed", "restore",
                     {"repository": repo, "revision": first, "seen": str(made["id"])})

    def test_a_wrong_change_is_named_and_nothing_is_kept(self):
        repo, ids, first = self.filled()
        good = {"op": "update", "item": ids["fire"], "title": "Fires"}
        for change, fields in (
                ({"op": "burn"}, {"changes.2.op": "versions_unknown_change"}),
                ("x", {"changes.2.op": "object_expected"}),
                ({"op": "update", "item": str(uuid4())}, {"changes.2.item": "unknown"}),
                ({"op": "update", "item": ids["fire"], "title": ""}, {"changes.2.title": "required"}),
                ({"op": "update", "item": ids["fire"], "colour": 1}, {"changes.2.colour": "unknown_field"}),
                ({"op": "update", "item": ids["fire"], "fields": {"x": 1}}, {"changes.2.fields.x": "unknown_field"}),
                ({"op": "update", "item": ids["fire"], "fields": [1]}, {"changes.2.fields": "object_expected"}),
                ({"op": "add", "type": "poem", "title": "X"}, {"changes.2.type": "versions_item_type_unknown"}),
                ({"op": "add", "type": "section"}, {"changes.2.title": "required"}),
                ({"op": "add", "type": "section", "title": "X", "body": "a\x00"}, {"changes.2.body": "invalid"}),
                ({"op": "add", "type": "section", "title": "X", "parent": "nope"}, {"changes.2.parent": "unknown"}),
                ({"op": "add", "type": "section", "title": "X", "after": ids["exits"]},
                 {"changes.2.after": "versions_not_a_sibling"}),
                ({"op": "move", "item": ids["safety"], "parent": ids["exits"]},
                 {"changes.2.parent": "versions_inside_itself"}),
                ({"op": "restore", "item": ids["fire"]}, {"changes.2.revision": "unknown"})):
            with self.subTest(change):
                self.wrong(fields, "save", {"repository": repo, "changes": [good, change], "seen": first})
        self.wrong({"changes": "required"}, "save", {"repository": repo, "changes": [], "seen": first})
        self.wrong({"changes": "too_many"}, "save", {"repository": repo, "changes": [good] * 501, "seen": first})
        self.assertEqual((self.head(repo), Content.objects.count(), Revision.objects.count()), (first, 5, 1))

    def test_a_tree_has_a_limit_to_its_depth(self):
        repo = self.repository()
        deep = [{"op": "add", "type": "section", "title": "0", "ref": "0"}] + [
            {"op": "add", "type": "section", "title": str(n), "ref": str(n), "parent": str(n - 1)}
            for n in range(1, 13)]
        self.wrong({"changes": "versions_too_deep"}, "save", {"repository": repo, "changes": deep, "seen": None})
        self.save(repo, *deep[:12])

    def test_many_saves_read_back_exactly_and_take_little_room(self):
        """Random saves against a copy of every tree, with snapshots and differences underneath."""
        rng = random.Random(7)
        repo = versions.create(self.ctx, "versions.document", "Long")["id"]
        made = versions.save(self.ctx, repo, [{"op": "add", "type": "section", "title": str(n), "ref": str(n)}
                                              for n in range(300)])
        ids, kept = list(made["added"].values()), []
        for n in range(80):
            changes = [{"op": "add", "type": "section", "title": f"new {n}", "ref": "new"}]
            for item in rng.sample(ids, 3):
                changes.append({"op": "update", "item": str(item), "title": f"{n} {item}"})
            changes.append({"op": "move", "item": str(rng.choice(ids)), "parent": None,
                            "after": None if rng.random() < 0.5 else "new"})
            gone = rng.choice(ids)
            changes.append({"op": "remove", "item": str(gone), "children": "keep"})
            ids.remove(gone)
            saved = versions.save(self.ctx, repo, changes)
            ids.append(saved["added"]["new"])
            shown = versions.tree(self.ctx, repo)
            kept.append((saved["revision"]["id"], [(i["id"], i["title"], i["parent"]) for i in shown["items"]]))
        for revision, was in kept:
            found = versions.tree(self.ctx, repo, revision)["items"]
            self.assertEqual([(i["id"], i["title"], i["parent"]) for i in found], was)
        rows = Revision.objects.filter(repository_id=repo)
        stored = sum(len(r.entries) for r in rows)
        self.assertGreater(rows.filter(snapshot_id=None).count(), 2)
        self.assertLess(stored, 81 * 300 / 4)


class Reading(VersionsTestCase):
    def test_comparing_shows_what_happened_to_each_item(self):
        repo, ids, first = self.filled()
        self.save(repo, {"op": "update", "item": ids["fire"], "title": "Fires", "body": "Run."},
                  {"op": "move", "item": ids["exits"], "parent": ids["safety"]},
                  {"op": "remove", "item": ids["leave"]},
                  {"op": "add", "type": "section", "title": "Heat"})
        shown = {i["title"]: (i["how"], i["title_before"]) for i in
                 self.op("compare", {"repository": repo, "old": first})["items"]}
        self.assertEqual(shown, {"Fires": (["edited"], "Fire"), "Exits": (["moved"], "Exits"),
                                 "Leave": (["removed"], "Leave"), "Heat": (["added"], None)})
        one = self.op("item.compare", {"repository": repo, "item": ids["fire"], "old": first})
        self.assertEqual((one["old"]["title"], one["new"]["title"]), ("Fire", "Fires"))
        self.assertEqual(one["body"], [{"old": 1, "new": 1, "lines": [["+", "Run."]]}])
        gone = self.op("item.compare", {"repository": repo, "item": ids["leave"], "old": first})
        self.assertIsNone(gone["new"])

    def test_history_goes_back_through_the_branch_it_started_from(self):
        repo, ids, _ = self.filled()  # 1
        self.save(repo, {"op": "update", "item": ids["fire"], "title": "2"})
        side = str(self.op("branch.create", {"repository": repo, "name": "Side"})["id"])
        self.save(repo, {"op": "update", "item": ids["fire"], "title": "3"})  # on main only
        self.save(repo, {"op": "update", "item": ids["water"], "title": "4"}, branch=side)
        deeper = str(self.op("branch.create", {"repository": repo, "name": "Deeper", "at": side})["id"])
        self.save(repo, {"op": "update", "item": ids["fire"], "title": "5"}, branch=side)
        self.save(repo, {"op": "update", "item": ids["fire"], "title": "6"}, branch=deeper)

        def numbers(**given):
            out, data = [], {"repository": repo, "limit": 2, **given}
            while True:
                page = self.op("history", data)
                out += [r["number"] for r in page["items"]]
                if page["next"] is None:
                    return out
                data["cursor"] = page["next"]

        self.assertEqual(numbers(), [3, 2, 1])
        self.assertEqual(numbers(at=side), [5, 4, 2, 1])
        self.assertEqual(numbers(at=deeper), [6, 4, 2, 1])
        self.assertEqual(numbers(at=deeper, item=ids["fire"]), [6, 2, 1])
        self.assertEqual(numbers(at=deeper, item=ids["water"]), [4, 1])

    def test_an_empty_repository_reads_as_empty(self):
        repo = self.repository()
        self.assertEqual(self.op("tree", {"repository": repo})["items"], [])
        self.assertEqual(self.op("history", {"repository": repo})["items"], [])
        self.assertEqual(self.op("compare", {"repository": repo})["items"], [])
        self.refused("versions_nothing_saved", "branch.create", {"repository": repo, "name": "X"})
        self.refused("versions_nothing_saved", "edition.create", {"repository": repo, "name": "X"})

    def test_nothing_is_reached_from_another_place_or_repository(self):
        repo, ids, first = self.filled()
        content = str(self.op("item.show", {"repository": repo, "items": [ids["fire"]]})["items"][0]["content"]["id"])
        elsewhere = self.directory.add()
        for p in PERMISSIONS:
            self.grants.grant(self.boss, p, elsewhere)
        self.missing("tree", {"repository": repo}, place=elsewhere)
        self.missing("repository.show", {"id": repo}, place=elsewhere)
        self.assertEqual(self.op("repository.list", place=elsewhere)["items"], [])
        other = self.repository("Other")
        self.missing("tree", {"repository": other, "at": first})
        self.missing("restore", {"repository": other, "revision": first, "seen": None})
        self.missing("branch.create", {"repository": other, "name": "X", "at": first})
        self.missing("edition.create", {"repository": other, "name": "X", "at": first})
        self.missing("content.erase", {"repository": other, "content": content})
        main = str(self.op("repository.show", {"id": repo})["main"])
        self.missing("save", {"repository": other, "branch": main, "seen": first,
                              "changes": [{"op": "remove", "item": ids["leave"]}]})
        self.missing("branch.update", {"repository": other, "id": main, "name": "X"})


class Branches(VersionsTestCase):
    def test_branches_keep_their_own_work(self):
        repo, ids, first = self.filled()
        side = self.op("branch.create", {"repository": repo, "name": " Side "}, self.writer_token)
        self.assertEqual((side["name"], str(side["head"])), ("Side", first))
        side = str(side["id"])
        self.save(repo, {"op": "remove", "item": ids["leave"]}, branch=side, token=self.writer_token)
        self.assertIn("Leave", self.outline(repo))
        self.assertNotIn("Leave", self.outline(repo, side))
        self.wrong({"name": "taken"}, "branch.create", {"repository": repo, "name": "SIDE"})
        self.wrong({"name": "taken"}, "branch.create", {"repository": repo, "name": "Main"})

    def test_a_protected_branch_takes_saves_from_managers_only(self):
        repo, ids, _ = self.filled()
        main = str(self.op("repository.show", {"id": repo})["main"])
        self.refused("versions_not_your_branch", "branch.update",
                     {"repository": repo, "id": main, "protected": True}, self.writer_token)
        self.op("branch.update", {"repository": repo, "id": main, "protected": True})
        change = {"op": "update", "item": ids["fire"], "title": "Fires"}
        with self.assertRaises(Conflict) as caught:
            self.save(repo, change, token=self.writer_token)
        self.assertEqual(caught.exception.code, "versions_branch_protected")
        self.refused("versions_branch_protected", "restore",
                     {"repository": repo, "revision": self.head(repo), "seen": self.head(repo)}, self.writer_token)
        self.save(repo, change)

    def test_closing_and_opening_again(self):
        repo, ids, _ = self.filled()
        main = str(self.op("repository.show", {"id": repo})["main"])
        side = str(self.op("branch.create", {"repository": repo, "name": "Side"}, self.writer_token)["id"])
        bosses = str(self.op("branch.create", {"repository": repo, "name": "Boss"})["id"])
        self.refused("versions_not_your_branch", "branch.update",
                     {"repository": repo, "id": bosses, "closed": True}, self.writer_token)
        self.refused("versions_main_stays", "branch.update", {"repository": repo, "id": main, "closed": True})
        self.op("branch.update", {"repository": repo, "id": side, "closed": True}, self.writer_token)
        self.refused("versions_branch_closed", "save", {
            "repository": repo, "branch": side, "seen": self.head(repo),
            "changes": [{"op": "remove", "item": ids["leave"]}]})
        self.assertEqual(len(self.op("branch.list", {"repository": repo})["items"]), 2)
        self.assertEqual(len(self.op("branch.list", {"repository": repo, "status": ""})["items"]), 3)
        self.op("branch.create", {"repository": repo, "name": "side"})
        self.wrong({"name": "taken"}, "branch.update", {"repository": repo, "id": side, "closed": False})
        self.op("branch.update", {"repository": repo, "id": side, "closed": False, "name": "Side 2"})


class Keeping(VersionsTestCase):
    def test_an_edition_stays_at_its_revision(self):
        repo, ids, first = self.filled()
        made = self.op("edition.create", {"repository": repo, "name": "2026 edition"})
        self.save(repo, {"op": "remove", "item": ids["leave"]})
        self.assertEqual(str(self.op("edition.list", {"repository": repo})["items"][0]["revision"]), first)
        self.wrong({"name": "taken"}, "edition.create", {"repository": repo, "name": "2026 Edition"})
        self.op("edition.remove", {"repository": repo, "id": str(made["id"])})
        self.missing("edition.remove", {"repository": repo, "id": str(made["id"])})

    def test_an_archived_repository_is_read_only_and_can_be_removed(self):
        repo, ids, first = self.filled()
        self.refused("versions_archive_first", "repository.remove", {"id": repo})
        self.op("repository.archive", {"id": repo})
        self.refused("versions_archived", "save", {"repository": repo, "seen": first,
                                                   "changes": [{"op": "remove", "item": ids["leave"]}]})
        self.refused("versions_archived", "branch.create", {"repository": repo, "name": "X"})
        self.refused("versions_archived", "repository.update", {"id": repo, "title": "X"})
        self.assertEqual(len(self.outline(repo)), 5)
        self.op("repository.archive", {"id": repo, "archived": False})
        self.op("repository.update", {"id": repo, "title": "Rules"})
        self.op("repository.archive", {"id": repo})
        self.op("repository.remove", {"id": repo})
        self.assertEqual((Revision.objects.count(), Content.objects.count(), Item.objects.count()), (0, 0, 0))

    def test_erased_text_is_gone_from_every_revision(self):
        repo, ids, first = self.filled()
        self.save(repo, {"op": "update", "item": ids["fire"], "body": "The password is 1234"})
        leaked = self.op("item.show", {"repository": repo, "items": [ids["fire"]]})["items"][0]["content"]["id"]
        self.save(repo, {"op": "update", "item": ids["fire"], "body": ""})
        self.op("content.erase", {"repository": repo, "content": str(leaked)})
        self.assertFalse(Content.objects.filter(body__contains="1234").exists())
        shown = self.op("history", {"repository": repo})["items"][1]
        said = self.op("item.show", {"repository": repo, "items": [ids["fire"]], "at": str(shown["id"])})["items"][0]
        self.assertTrue(said["content"]["erased"])
        self.assertEqual(self.outline(repo), self.outline(repo, first))
        # what was erased while in use is written anew
        now = self.op("item.show", {"repository": repo, "items": [ids["fire"]]})["items"][0]["content"]["id"]
        self.op("content.erase", {"repository": repo, "content": str(now)})
        self.save(repo, {"op": "update", "item": ids["fire"], "title": "Fire"})
        self.assertIn("  Fire", self.outline(repo))

    def test_files_are_kept_while_any_content_names_them(self):
        repo, ids, _ = self.filled()
        started = self.op("file.upload", {"name": "plan.pdf", "content_type": "application/pdf", "size": 9})
        file = str(started["file"]["id"])
        self.save(repo, {"op": "update", "item": ids["fire"], "fields": {"attachments": [file]}})
        self.save(repo, {"op": "update", "item": ids["fire"], "body": "See the plan."})
        contents = [str(x.id) for x in Content.objects.filter(files__contains=[file]).order_by("id")]
        self.assertEqual(len(contents), 2)
        given = {"repository": repo, "content": contents[0], "file": file}
        self.assertTrue(self.op("file.open", given)["url"])
        self.missing("file.open", {**given, "file": str(uuid4())})
        self.missing("file.open", {**given, "repository": self.repository("Other")})
        self.op("content.erase", {"repository": repo, "content": contents[0]})
        self.assertEqual(File.objects.get(id=file).status, "ready")
        self.op("content.erase", {"repository": repo, "content": contents[1]})
        self.assertEqual(File.objects.get(id=file).status, "deleted")
        foreign = File.objects.get(id=file)
        foreign.id, foreign.status, foreign.purpose = uuid4(), "ready", "form.answer"
        foreign.save(force_insert=True)
        self.wrong({"changes.1.fields": "versions_file_unknown"}, "save", {
            "repository": repo, "seen": self.head(repo),
            "changes": [{"op": "update", "item": ids["leave"], "fields": {"attachments": [str(foreign.id)]}}]})

    def test_a_persons_name_goes_and_their_work_stays(self):
        repo, _, _ = self.filled()
        self.assertEqual(len(erasing.export(self.ctx, self.boss.id)), 1)
        self.assertEqual(erasing.forget(self.ctx, self.boss.id), 3)  # repository, branch, revision
        self.assertIsNone(self.op("history", {"repository": repo})["items"][0]["created_by"])


class Kinds(VersionsTestCase):
    def course_(self):
        return versions.create(self.ctx, "test.course", "Bees", subject_type="test.course", subject_id="7")["id"]

    def invalid(self, fields, *changes, repo=None):
        with self.assertRaises(Invalid) as caught:
            versions.save(self.ctx, repo or self.course_(), list(changes))
        self.assertEqual(caught.exception.fields, fields)

    def test_a_managed_kind_is_its_packages_alone(self):
        repo = self.course_()
        self.assertEqual([k["kind"] for k in self.op("kind.list")["kinds"]], ["versions.document"])
        self.assertEqual(self.op("repository.list")["items"], [])
        self.missing("tree", {"repository": str(repo)})
        self.missing("repository.archive", {"id": str(repo)})
        self.wrong({"kind": "versions_kind_unknown"}, "repository.create", {"title": "X", "kind": "test.course"})
        self.wrong({"kind": "versions_kind_unknown"}, "repository.create",
                   {"title": "X", "kind": "versions.repository"})
        self.assertEqual([r["id"] for r in versions.about(self.ctx, "test.course", 7)], [repo])

    def test_the_kind_says_what_goes_where_and_how_it_is_kept(self):
        repo = self.course_()
        unit = {"op": "add", "type": "unit", "title": "Hives", "ref": "u"}
        lesson = {"op": "add", "type": "lesson", "title": "Tools", "parent": "u", "fields": {"minutes": 5}, "ref": "l"}
        self.invalid({"changes.1.parent": "versions_wrong_place"}, {**lesson, "parent": None}, repo=repo)
        self.invalid({"changes.2.parent": "versions_wrong_place"}, unit, {**unit, "ref": "v", "parent": "u"}, repo=repo)
        self.invalid({"changes.1.body": "versions_no_body"}, {**unit, "body": "x"}, repo=repo)
        self.invalid({"changes.2.fields.minutes": "required"}, unit, {**lesson, "fields": {}}, repo=repo)
        self.invalid({"changes.2.body": "invalid"}, unit, {**lesson, "body": "a secret"}, repo=repo)
        made = versions.save(self.ctx, repo, [unit, {**lesson, "body": "smoke"}])
        u, lesson_id = made["added"]["u"], made["added"]["l"]
        # keeping the lessons of a removed unit would put them at the top
        self.invalid({"changes.1.parent": "versions_wrong_place"}, {"op": "remove", "item": u, "children": "keep"},
                     repo=repo)
        versions.save(self.ctx, repo, [{"op": "update", "item": lesson_id, "fields": {"level": "easy"}}])
        said = versions.items(self.ctx, repo, [lesson_id])[0]["content"]
        self.assertEqual((said["body"], said["fields"]), ("SMOKE", {"minutes": "5", "level": "easy"}))
        versions.save(self.ctx, repo, [{"op": "update", "item": lesson_id, "fields": {"level": None}}])
        self.assertEqual(versions.items(self.ctx, repo, [lesson_id])[0]["content"]["fields"], {"minutes": "5"})

    def test_without_its_package_a_repository_can_still_be_read_by_the_api(self):
        repo = self.course_()
        versions.save(self.ctx, repo, [{"op": "add", "type": "unit", "title": "Hives"}])
        self.course.type = "test.gone"
        self.assertEqual(versions.tree(self.ctx, repo)["items"][0]["title"], "Hives")
        with self.assertRaises(Conflict) as caught:
            versions.save(self.ctx, repo, [{"op": "add", "type": "unit", "title": "Honey"}])
        self.assertEqual(caught.exception.code, "versions_kind_missing")

    def test_permissions(self):
        self.assertEqual(MANAGE, "versions.manage")
        reader, _ = self.staff([READ])
        repo, ids, first = self.filled()
        self.op("tree", {"repository": repo}, reader)
        with self.assertRaises(Forbidden):
            self.op("save", {"repository": repo, "changes": [{"op": "remove", "item": ids["leave"]}], "seen": first},
                    reader)
        for operation, data in (("content.erase", {"repository": repo, "content": first}),
                                ("edition.create", {"repository": repo, "name": "X"}),
                                ("repository.archive", {"id": repo})):
            with self.subTest(operation), self.assertRaises(Forbidden):
                self.op(operation, data, self.writer_token)


class AtOnce(TransactionTestCase):
    """Two people press save at the same moment."""

    def test_one_save_wins_and_the_other_is_told(self):
        key = uuid4()
        place = ContainerRef(id=key, kind="organisation", path=(key,), boundary=key)
        ctx = Context(actor=ActorRef(uuid4(), "person"), container=place, request_id=new_id(), now=timezone.now())
        with transaction.atomic():
            repo = versions.create(ctx, "versions.document", "Handbook")["id"]
            first = versions.save(ctx, repo, [{"op": "add", "type": "section", "title": "A", "ref": "a"}])
        seen, item = first["revision"]["id"], first["added"]["a"]
        barrier, out = threading.Barrier(4), []

        def save(n):
            try:
                barrier.wait(10)
                with transaction.atomic():
                    versions.save(ctx, repo, [{"op": "update", "item": item, "title": f"A{n}"}], seen=seen)
                out.append("saved")
            except Conflict as exc:
                out.append(exc.code)
            except Exception as exc:
                out.append(repr(exc))
            finally:
                connection.close()

        threads = [threading.Thread(target=save, args=(n,)) for n in range(4)]
        for x in threads:
            x.start()
        for x in threads:
            x.join(30)
        self.assertEqual(sorted(out), ["saved", *["versions_out_of_date"] * 3])
        self.assertEqual(versions.repository(ctx, repo)["revisions"], 2)
        self.assertIsInstance(repo, UUID)
