"""The merge rules alone, against random work and simple slow answers."""
import random
from uuid import UUID, uuid4

from django.test import SimpleTestCase

from siliconie.merging.domain import texts, trees
from siliconie.merging.domain.errors import Rejected
from siliconie.merging.domain.graph import Graph
from siliconie.merging.domain.trees import PLACE, REMOVED, SOURCE, TARGET, TITLE, Node, Says, Tree


class Book:
    """Contents kept in a dict."""

    def __init__(self):
        self.kept = {}

    def add(self, title, body="", **fields):
        key = uuid4()
        self.kept[key] = {"title": title, "body": body, "fields": fields}
        return key

    def says(self):
        return Says(lambda ids: {i: self.kept[i] for i in ids})


class Sketch:
    """A tree as plain lists, changed one thing at a time."""

    def __init__(self, book, of=None):
        self.book = book
        self.kids = {p: list(k) for p, k in of.kids.items()} if of else {None: []}
        self.content = dict(of.content) if of else {}

    def add(self, title, parent=None, at=None, body="", **fields):
        item = uuid4()
        self.content[item] = self.book.add(title, body, **fields)
        self.kids[item] = []
        self.kids[parent].insert(len(self.kids[parent]) if at is None else at, item)
        return item

    def edit(self, item, **new):
        said = self.book.kept[self.content[item]]
        fields = {**said["fields"], **new.pop("fields", {})}
        said = {**said, **new}
        self.content[item] = self.book.add(said["title"], said["body"], **fields)

    def parent(self, item):
        return next(p for p, k in self.kids.items() if item in k)

    def inside(self, item):
        return [item, *(y for x in self.kids[item] for y in self.inside(x))]

    def move(self, item, parent=None, at=None):
        self.kids[self.parent(item)].remove(item)
        self.kids[parent].insert(len(self.kids[parent]) if at is None else at, item)

    def remove(self, item):
        gone = self.inside(item)
        self.kids[self.parent(item)].remove(item)
        for x in gone:
            del self.kids[x], self.content[x]

    def tree(self):
        out = []

        def walk(parent):
            for x in self.kids[parent]:
                out.append((x, Node(self.content[x], parent)))
                walk(x)
        walk(None)
        return Tree(out)

    def play(self, rng, times):
        for _ in range(times):
            items = list(self.content)
            what = rng.random()
            if what < 0.3 or len(items) < 3:
                parent = rng.choice([None, *items])
                self.add(f"new {rng.random()}", parent, rng.randint(0, len(self.kids[parent])))
            elif what < 0.5:
                self.edit(rng.choice(items), title=f"title {rng.random()}")
            elif what < 0.85:
                item = rng.choice(items)
                parent = rng.choice([x for x in [None, *items] if x is None or x not in self.inside(item)])
                self.move(item, parent, 0 if rng.random() < 0.5 else None)
            else:
                self.remove(rng.choice(items))
        return self


def none(item):
    return set()


def flat(tree):
    """Everything there is to a tree, order included."""
    return [(x, tree.nodes[x]) for x in tree.walk()]


class Trees(SimpleTestCase):
    def three(self, seed, size=12, work=8):
        rng, book = random.Random(seed), Book()
        base = Sketch(book).play(rng, size)
        one, two = (Sketch(book, base).play(rng, work).tree() for _ in range(2))
        return rng, book, base.tree(), one, two

    def sound(self, tree):
        """Every item is there once, under one that is there, and not under itself."""
        self.assertEqual(len(list(tree.walk())), len(tree.nodes))

    def test_work_on_one_side_is_taken_as_it_is(self):
        for seed in range(400):
            _, book, base, target, source = self.three(seed)
            for t, s, wanted in ((base, source, source), (target, base, target), (target, target, target)):
                out = trees.merge(base, t, s, book.says(), none)
                self.assertEqual((flat(out.tree), out.conflicts), (flat(wanted), []), seed)

    def test_random_work_on_both_sides_always_makes_a_sound_tree(self):
        seen = set()
        for seed in range(3000):
            rng, book, base, target, source = self.three(seed)
            out = trees.merge(base, target, source, book.says(), none)
            self.sound(out.tree)
            seen |= {c.part for c in out.conflicts}
            settled = {}
            for _ in range(40):  # settling one can bring up another
                out = trees.merge(base, target, source, book.says(), none, settled)
                self.sound(out.tree)
                if not out.open:
                    break
                settled.update({(c.item, c.part): (rng.choice([TARGET, SOURCE, "old"]), None) for c in out.open})
            self.assertEqual(out.open, [], seed)
        self.assertEqual(seen, {TITLE, PLACE, REMOVED})

    def test_nothing_a_side_did_is_lost_unsaid(self):
        """What only one side touched is as that side left it, unless it is told as a conflict."""
        for seed in range(1500):
            _, book, base, target, source = self.three(seed)
            out = trees.merge(base, target, source, book.says(), none)
            told = {c.item for c in out.conflicts} | {x for c in out.conflicts for x in c.because}
            for item in {*base.nodes, *target.nodes, *source.nodes} - told:
                b, t, s = (x.nodes.get(item) for x in (base, target, source))
                if t == b or s == b:
                    wanted, got = (s if t == b else t), out.tree.nodes.get(item)
                    if wanted is None and got is not None:  # kept, for what is now in it
                        below = [x for x in out.tree.under(item)]
                        self.assertTrue(below, seed)
                    elif wanted is not None:
                        self.assertIsNotNone(got, seed)
                        self.assertEqual(got, wanted, seed)

    def test_the_same_conflicts_whichever_way_round(self):
        for seed in range(500):
            _, book, base, target, source = self.three(seed, work=4)
            one = trees.merge(base, target, source, book.says(), none)
            two = trees.merge(base, source, target, book.says(), none)
            titles = [{c.item for c in x.conflicts if c.part == TITLE} for x in (one, two)]
            self.assertEqual(*titles, seed)
            self.assertEqual(bool(one.conflicts), bool(two.conflicts), seed)

    def test_the_changes_told_are_the_changes_made(self):
        for seed in range(500):
            _, book, base, target, source = self.three(seed)
            out = trees.merge(base, target, source, book.says(), none)
            for item in {*target.nodes, *out.tree.nodes}:
                if target.nodes.get(item) != out.tree.nodes.get(item):
                    self.assertIn(item, out.changed, seed)
            if not out.changed:
                self.assertEqual(flat(out.tree), flat(target), seed)

    def test_taking_some_and_then_the_rest_is_taking_all(self):
        """The old system forgot what was left."""
        for seed in range(1500):
            rng, book, base, _, source = self.three(seed)
            every = sorted(trees.changes(base, source), key=str)
            if not every:
                continue
            some, taken = trees.only(base, source, rng.sample(every, rng.randint(1, len(every))))
            self.sound(some)
            self.assertLessEqual(taken, set(every), seed)
            first = trees.merge(base, base, some, book.says(), none)
            self.assertEqual(first.conflicts, [], seed)
            then = trees.merge(trees.over(base, source, taken), first.tree, source, book.says(), none)
            self.sound(then.tree)
            self.assertEqual(then.conflicts, [], seed)
            self.assertEqual(then.tree.nodes, source.nodes, seed)

    def test_parts_of_one_item_merge_on_their_own(self):
        book = Book()
        base = Sketch(book)
        item = base.add("Intro", body="one\ntwo\nthree", minutes=5, level="easy", tags=["a", "b"])
        target, source = Sketch(book, base), Sketch(book, base)
        target.edit(item, title="Welcome", body="ONE\ntwo\nthree", fields={"tags": ["a", "b", "c"], "level": "hard"})
        source.edit(item, body="one\ntwo\nTHREE", fields={"minutes": 9, "tags": ["b", "d"], "level": "mid"})
        says = book.says()
        out = trees.merge(base.tree(), target.tree(), source.tree(), says, lambda x: {"tags"})
        self.assertEqual([(c.part, c.old, c.target, c.source) for c in out.open],
                         [("fields.level", "easy", "hard", "mid")])
        self.assertEqual(says[out.tree.nodes[item].content], {
            "title": "Welcome", "body": "ONE\ntwo\nTHREE",
            "fields": {"minutes": 9, "level": "hard", "tags": ["b", "c", "d"]}})
        settled = {(item, "fields.level"): ("value", "new")}
        out = trees.merge(base.tree(), target.tree(), source.tree(), says, lambda x: {"tags"}, settled)
        self.assertEqual((out.open, says[out.tree.nodes[item].content]["fields"]["level"]), ([], "new"))

    def test_removed_here_and_changed_there(self):
        book = Book()
        base = Sketch(book)
        unit = base.add("Unit")
        lesson = base.add("Lesson", unit)
        target, source = Sketch(book, base), Sketch(book, base)
        target.remove(unit)
        source.edit(lesson, title="Better")
        args = base.tree(), target.tree(), source.tree(), book.says(), none
        out = trees.merge(*args)
        self.assertEqual([(c.item, c.part, c.target, c.source) for c in out.open], [(lesson, REMOVED, False, True)])
        self.assertEqual(list(out.tree.walk()), [unit, lesson])
        key = (lesson, REMOVED)
        self.assertEqual(list(trees.merge(*args, {key: (TARGET, None)}).tree.walk()), [])
        self.assertEqual(flat(trees.merge(*args, {key: (SOURCE, None)}).tree), flat(source.tree()))
        self.assertEqual(flat(trees.merge(*args, {key: ("old", None)}).tree), flat(base.tree()))

    def test_something_new_in_what_the_other_removed(self):
        book = Book()
        base = Sketch(book)
        unit = base.add("Unit")
        target, source = Sketch(book, base), Sketch(book, base)
        target.remove(unit)
        new = source.add("New", unit)
        args = base.tree(), target.tree(), source.tree(), book.says(), none
        (only,) = trees.merge(*args).open
        self.assertEqual((only.item, only.part, only.because), (unit, REMOVED, [new]))
        self.assertEqual(list(trees.merge(*args, {(unit, REMOVED): (TARGET, None)}).tree.walk()), [])
        self.assertEqual(list(trees.merge(*args, {(unit, REMOVED): (SOURCE, None)}).tree.walk()), [unit, new])

    def test_each_moved_under_the_other(self):
        book = Book()
        base = Sketch(book)
        a, b = base.add("A"), base.add("B")
        target, source = Sketch(book, base), Sketch(book, base)
        target.move(a, b)
        source.move(b, a)
        args = base.tree(), target.tree(), source.tree(), book.says(), none
        (only,) = trees.merge(*args).open
        self.assertEqual(only.part, PLACE)
        for take, wanted in ((TARGET, target), (SOURCE, source)):
            out = trees.merge(*args, {(only.item, PLACE): (take, None)})
            self.assertEqual((flat(out.tree), out.open), (flat(wanted.tree()), []))

    def test_new_items_keep_their_neighbours(self):
        book = Book()
        base = Sketch(book)
        ids = [base.add(x) for x in "abcd"]
        target, source = Sketch(book, base), Sketch(book, base)
        target.move(ids[3], None, 0)  # d a b c
        target.add("t", None, 2)  # d a t b c
        source.add("s", None, 1)  # a s b c d
        source.add("z", None)  # a s b c d z
        says = book.says()
        out = trees.merge(base.tree(), target.tree(), source.tree(), says, none)
        self.assertEqual("".join(says[out.tree.nodes[x].content]["title"] for x in out.tree.walk()), "dzatsbc")

    def test_a_choice_that_makes_no_sense_is_refused(self):
        book = Book()
        base = Sketch(book)
        item = base.add("A")
        target, source = Sketch(book, base), Sketch(book, base)
        target.edit(item, title="B")
        source.edit(item, title="C")
        with self.assertRaises(Rejected):
            trees.merge(base.tree(), target.tree(), source.tree(), book.says(), none,
                        {(item, TITLE): ("both", None)})


class Texts(SimpleTestCase):
    def test_changes_in_different_places_all_come_through(self):
        for seed in range(500):
            rng = random.Random(seed)
            old = [f"line {n}" for n in range(30)]
            spots = rng.sample(range(0, 30, 2), 10)  # never side by side
            sides, wanted = (list(old), list(old)), list(old)
            for n, at in enumerate(spots):
                new = rng.choice([None, f"new {at}", f"two {at}\nlines {at}"])
                for text in (sides[n % 2], wanted):
                    text[at] = new
            target, source, merged = ("\n".join(x for x in text if x is not None) for text in (*sides, wanted))
            self.assertEqual(texts.whole(texts.merge("\n".join(old), target, source)), merged, seed)
            self.assertFalse([x for x in texts.merge("\n".join(old), target, source) if isinstance(x, texts.Clash)])

    def test_one_side_or_the_same_on_both(self):
        for seed in range(1000):
            rng = random.Random(seed)
            old, new, other = ("\n".join(rng.choice("abc") for _ in range(rng.randint(0, 9))) for _ in range(3))
            for t, s, wanted in ((old, new, new), (new, old, new), (new, new, new)):
                parts = texts.merge(old, t, s)
                self.assertEqual(texts.whole(parts), wanted, (seed, parts))
            parts = texts.merge(old, new, other)  # each clash taken one way, and no line that nobody wrote
            for take in ("target", "source", "both", "old"):
                self.assertLessEqual(set(texts.whole(parts, take).split("\n")), {*"abc", ""})

    def test_the_same_lines_changed_twice(self):
        parts = texts.merge("a\nb\nc", "a\nB1\nc", "a\nB2\nc")
        self.assertEqual(parts, ["a", texts.Clash(("b",), ("B1",), ("B2",)), "c"])
        self.assertEqual(texts.whole(parts, "both"), "a\nB1\nB2\nc")
        self.assertEqual(texts.whole(parts, "old"), "a\nb\nc")

    def test_written_at_the_same_spot_or_beside(self):
        self.assertEqual(texts.merge("a\nb", "a\nx\nb", "a\ny\nb"), ["a", texts.Clash((), ("x",), ("y",)), "b"])
        self.assertEqual(texts.whole(texts.merge("a\nb", "a\nx\nb", "a\nB")), "a\nx\nB")
        self.assertEqual(texts.whole(texts.merge("a\nb", "A\nb", "a\nx\nb")), "A\nx\nb")


class Graphs(SimpleTestCase):
    def test_random_histories_agree_with_a_slow_answer(self):
        for seed in range(400):
            rng = random.Random(seed)
            ids = [UUID(int=rng.getrandbits(128)) for _ in range(40)]
            rows, behind = [], {}
            for n, x in enumerate(ids):
                before = rng.sample(ids[max(0, n - 6):n], min(n, rng.choice([1, 1, 2])))
                rows.append((x, n + 1, *(before + [None, None])[:2]))
                behind[x] = {x}.union(*(behind[y] for y in before))
            size = rng.choice([1, 3, 100])
            graph = Graph(40, lambda upto: [r for r in reversed(rows) if r[1] <= upto][:size])
            for _ in range(10):
                a, b = rng.choice(ids), rng.choice(ids)
                both = behind[a] & behind[b]
                best = {x for x in both if not any(x != y and x in behind[y] for y in both)}
                self.assertEqual((set(graph.common(a, b)), graph.behind(a, b)), (best, a in behind[b]), seed)
