import threading
from contextlib import ExitStack
from typing import Any
from uuid import uuid4

from django.db import connection, transaction
from django.test import SimpleTestCase, TransactionTestCase
from django.utils import timezone

from siliconie.kernel import Conflict, Invalid, NotFound, TypeSpec, deliver, new_id, plugin, registry, types
from siliconie.kernel.context import ActorRef, ContainerRef, Context
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.links.application import personal
from siliconie.links.domain import entities as e
from siliconie.links.domain import rules
from siliconie.links.domain.errors import Refused, Rejected
from siliconie.links.infrastructure.kinds import KINDS
from siliconie.links.interface import api as links
from siliconie.links.interface.ends import End, Kind
from siliconie.links.interface.member import USE
from siliconie.links.models import Link
from siliconie.versions.infrastructure.linking import Items, Repositories

ITEM, REPO = "versions.item", "versions.repository"
READ, WRITE, MANAGE = "versions.read", "versions.write", "versions.manage"


class Layers(LayerTests):
    package = "siliconie.links"


class Attacks(AttackTests):
    packages = ["links"]


class Rules(SimpleTestCase):
    def test_types_and_ids_are_checked(self):
        self.assertEqual(rules.end_type(" versions.item ", "from_type"), "versions.item")
        for bad in ("", "item", "Versions.Item", "x" * 101 + ".y"):
            with self.subTest(bad=bad), self.assertRaises(Rejected):
                rules.end_type(bad, "from_type")
        for bad in ("", "a b", "x" * 65, "<b>"):
            with self.subTest(bad=bad), self.assertRaises(Rejected):
                rules.end_id(bad, "from_id")
        with self.assertRaises(Rejected):
            rules.note("x" * 501)

    def test_a_circle_is_found_however_far_round(self):
        chain = {("t.a", "1"): [("t.a", "2")], ("t.a", "2"): [("t.a", "3")]}

        def onward(keys):
            return [x for k in keys for x in chain.get(k, [])]

        self.assertTrue(rules.circles(e.End("t.a", "3"), e.End("t.a", "1"), onward))
        self.assertFalse(rules.circles(e.End("t.a", "1"), e.End("t.a", "3"), onward))

    def test_a_kind_that_reads_both_ways_counts_either_way_round(self):
        related, supports = e.KindRules("related", symmetric=True), e.KindRules("supports")
        self.assertTrue(rules.duplicate(related, "", e.CONFIRMED))
        self.assertFalse(rules.duplicate(related, "", e.SUGGESTED))
        self.assertFalse(rules.duplicate(supports, "", e.CONFIRMED))
        self.assertTrue(rules.duplicate(supports, e.SUGGESTED, ""))


class LinksTestCase(KernelTestCase):
    """Documents' items in two places. The writer may change place A's documents, the reader only read them, and the
    stranger has nothing there."""

    def setUp(self):
        super().setUp()
        self.a, self.b = self.directory.add(), self.directory.add()
        self.writer_token, self.writer = self.person({self.a: [READ, WRITE, MANAGE]})
        self.reader_token, self.reader = self.person({self.a: [READ]})
        self.stranger_token, self.stranger = self.person({})
        self.doc, self.ids = self.document(self.a, "Handbook", "Safety", "Fire", "Exits", "Water")

    def person(self, grants):
        token, actor = self.auth.issue()
        for place in (self.a, self.b):
            self.grants.grant(actor, USE, place)
        for place, permissions in grants.items():
            for p in permissions:
                self.grants.grant(actor, p, place)
        return token, actor

    def staff_token(self, place):
        token, actor = self.auth.issue()
        for p in (READ, WRITE, MANAGE):
            self.grants.grant(actor, p, place)
        return token

    def document(self, place, title, *items):
        token = self.staff_token(place)
        repo = str(self.call("versions.repository.create", {"title": title}, token=token, container=place).data["id"])
        made = self.call("versions.save", {"repository": repo, "seen": None, "changes": [
            {"op": "add", "type": "section", "title": t, "ref": t} for t in items]}, token=token, container=place).data
        return repo, {k: str(v) for k, v in made["added"].items()}

    def op(self, name, data, token=None, place=None):
        with self.captureOnCommitCallbacks(execute=True):
            out = self.call(f"links.{name}", data, token=token or self.writer_token, container=place or self.a).data
            deliver()
        return out

    def link(self, kind, a, b, token=None, **extra):
        return self.op("create", {"kind": kind, "from_type": ITEM, "from_id": a, "to_type": ITEM, "to_id": b,
                                  **extra}, token)

    def refused(self, code, name, data, token=None):
        with self.assertRaises(Conflict) as caught:
            self.op(name, data, token)
        self.assertEqual(caught.exception.code, code)

    def wrong(self, fields, name, data, token=None):
        with self.assertRaises(Invalid) as caught:
            self.op(name, data, token)
        self.assertEqual(caught.exception.fields, fields)

    def listed(self, item, token=None, **extra):
        return self.op("list", {"type": ITEM, "id": item, **extra}, token)["items"]


class Linking(LinksTestCase):
    def test_someone_who_may_change_a_thing_links_it_and_both_ends_show_the_link(self):
        made = self.link("supports", self.ids["Fire"], self.ids["Exits"], note="Exits are how you escape a fire")
        self.assertEqual((made["status"], made["label"], made["inverse"]), ("confirmed", "supports", "supported by"))
        self.assertEqual((made["from"]["title"], made["to"]["title"]), ("Fire", "Exits"))
        self.assertEqual(made["from"]["within"], "Handbook")
        self.assertEqual(made["place"], str(self.a.id))
        for item in ("Fire", "Exits"):
            shown = self.listed(self.ids[item], self.reader_token)
            self.assertEqual([x["id"] for x in shown], [made["id"]])
        kinds = [k["kind"] for k in self.op("kind.list", {})["items"]]
        self.assertEqual(kinds, sorted(["related", "replaces", "supports", "contradicts", "cites", "depends_on"]))

    def test_someone_who_may_only_read_suggests_and_a_writer_decides(self):
        asked = self.link("cites", self.ids["Water"], self.ids["Safety"], token=self.reader_token)
        self.assertEqual(asked["status"], "suggested")
        self.refused("links_may_not_decide", "decide", {"id": asked["id"], "accept": True}, self.reader_token)
        self.refused("links_already", "create", {"kind": "cites", "from_type": ITEM, "from_id": self.ids["Water"],
                                                 "to_type": ITEM, "to_id": self.ids["Safety"]})
        decided = self.op("decide", {"id": asked["id"], "accept": True})
        self.assertEqual((decided["status"], decided["decided_by"]), ("confirmed", str(self.writer.id)))
        self.refused("links_not_suggested", "decide", {"id": asked["id"], "accept": False})
        self.refused("links_may_not_remove", "remove", {"id": asked["id"]}, self.reader_token)
        self.op("remove", {"id": asked["id"]})
        self.assertEqual(self.listed(self.ids["Water"]), [])

    def test_a_rejected_suggestion_is_kept_out_of_sight_and_may_be_asked_again(self):
        asked = self.link("related", self.ids["Water"], self.ids["Fire"], token=self.reader_token)
        self.op("decide", {"id": asked["id"], "accept": False})
        self.assertEqual(self.listed(self.ids["Water"], self.reader_token), [])
        self.assertEqual(self.listed(self.ids["Water"], self.reader_token, status="rejected"), [])
        self.assertEqual([x["id"] for x in self.listed(self.ids["Water"], status="rejected")], [asked["id"]])
        again = self.link("related", self.ids["Water"], self.ids["Fire"], token=self.reader_token)
        self.assertEqual(again["status"], "suggested")
        self.op("remove", {"id": again["id"]}, self.reader_token)  # their own suggestion

    def test_the_rules_of_a_kind_hold(self):
        fire, exits, water = self.ids["Fire"], self.ids["Exits"], self.ids["Water"]
        self.refused("links_to_itself", "create", {"kind": "related", "from_type": ITEM, "from_id": fire,
                                                   "to_type": ITEM, "to_id": fire})
        self.link("related", fire, exits)
        self.refused("links_already", "create", {"kind": "related", "from_type": ITEM, "from_id": exits,
                                                 "to_type": ITEM, "to_id": fire})
        self.link("supports", fire, exits)
        self.link("supports", exits, fire)  # each supports the other: allowed, it is not a circle kind
        self.link("replaces", fire, exits)
        self.link("replaces", exits, water)
        self.refused("links_circle", "create", {"kind": "replaces", "from_type": ITEM, "from_id": water,
                                                "to_type": ITEM, "to_id": fire})
        self.wrong({"kind": "links_kind_unknown"}, "create", {"kind": "loves", "from_type": ITEM, "from_id": fire,
                                                              "to_type": ITEM, "to_id": exits})
        self.wrong({"from_type": "links_type_unknown"}, "create", {
            "kind": "related", "from_type": "nothing.here", "from_id": fire, "to_type": ITEM, "to_id": exits})
        self.wrong({"to_id": "links_bad_id"}, "create", {"kind": "related", "from_type": ITEM, "from_id": fire,
                                                         "to_type": ITEM, "to_id": "no such"})
        with self.assertRaises(NotFound):
            self.link("related", fire, str(uuid4()))

    def test_a_kind_may_say_what_it_joins(self):
        class Interprets(Kind):
            kind, label, inverse = "interprets", "interprets", "interpreted by"
            from_types, to_types = (ITEM,), (ITEM,)

        class Twin(Kind):
            kind, label, same_type = "twin", "twin of", True

        with registry.use("links.kind", *[k() for k in KINDS], Interprets(), Twin()):
            self.link("interprets", self.ids["Fire"], self.ids["Exits"])
            self.wrong({"to_type": "links_kind_not_to"}, "create", {
                "kind": "interprets", "from_type": ITEM, "from_id": self.ids["Fire"], "to_type": REPO,
                "to_id": self.doc})
            self.wrong({"to_type": "links_kind_same_type"}, "create", {
                "kind": "twin", "from_type": ITEM, "from_id": self.ids["Fire"], "to_type": REPO, "to_id": self.doc})

    def test_a_whole_document_can_be_linked_too(self):
        other, _ = self.document(self.a, "Old handbook", "Rules")
        made = self.op("create", {"kind": "replaces", "from_type": REPO, "from_id": self.doc, "to_type": REPO,
                                  "to_id": other})
        self.assertEqual((made["from"]["title"], made["to"]["title"]), ("Handbook", "Old handbook"))

    def test_one_thing_has_at_most_so_many_links(self):
        now = timezone.now()
        Link.objects.bulk_create([Link(id=new_id(), container_id=self.a.id, kind="cites", from_type=ITEM,
                                       from_id=self.ids["Fire"], to_type="t.x", to_id=str(n), status="confirmed",
                                       created_at=now) for n in range(e.MAX_FROM)])
        self.refused("links_too_many", "create", {"kind": "related", "from_type": ITEM, "from_id": self.ids["Fire"],
                                                  "to_type": ITEM, "to_id": self.ids["Water"]})

    def test_a_suggestion_does_not_keep_those_who_may_from_linking(self):
        fire, exits = self.ids["Fire"], self.ids["Exits"]
        asked = self.link("replaces", fire, exits, token=self.reader_token)
        self.link("replaces", exits, fire)  # the other way round: only links that stand make a circle
        self.refused("links_circle", "decide", {"id": asked["id"], "accept": True})
        self.assertEqual(self.op("decide", {"id": asked["id"], "accept": False})["from"]["title"], "Fire")
        far, theirs = self.document(self.b, "Their policy", "Fire drills")
        for who in (self.writer, self.reader):
            self.grants.grant(who, READ, self.b)
        asked = self.link("related", theirs["Fire drills"], fire, token=self.reader_token)
        self.link("related", fire, theirs["Fire drills"])  # the writer may not decide the suggestion, but may link
        self.grants.grant(self.writer, WRITE, self.b)
        self.refused("links_already", "decide", {"id": asked["id"], "accept": True})

    def test_suggestions_have_their_own_room(self):
        now, fire, water = timezone.now(), self.ids["Fire"], self.ids["Water"]
        Link.objects.bulk_create([Link(id=new_id(), container_id=self.a.id, kind="cites", from_type=ITEM, from_id=fire,
                                       to_type="t.x", to_id=str(n), status="suggested", created_at=now)
                                  for n in range(e.MAX_WAITING)])
        asked = {"kind": "related", "from_type": ITEM, "from_id": fire, "to_type": ITEM, "to_id": water}
        self.refused("links_too_many_waiting", "create", asked, self.reader_token)
        self.assertEqual(self.op("create", asked)["status"], "confirmed")

    def test_a_long_list_comes_in_pages(self):
        for name in ("Safety", "Exits", "Water"):
            self.link("related", self.ids["Fire"], self.ids[name])
        first = self.op("list", {"type": ITEM, "id": self.ids["Fire"], "limit": 2})
        second = self.op("list", {"type": ITEM, "id": self.ids["Fire"], "limit": 2, "cursor": first["next"]})
        self.assertEqual(len(first["items"]), 2)
        self.assertEqual(([x["to"]["title"] for x in second["items"]], second["next"]), (["Water"], None))


class Seeing(LinksTestCase):
    def test_nobody_sees_or_links_what_they_may_not_see(self):
        fire, exits = self.ids["Fire"], self.ids["Exits"]
        made = self.link("supports", fire, exits)
        for name, data in (("list", {"type": ITEM, "id": fire}), ("map", {"type": ITEM, "id": fire}),
                           ("create", {"kind": "related", "from_type": ITEM, "from_id": fire, "to_type": ITEM,
                                       "to_id": exits})):
            with self.subTest(op=name), self.assertRaises(NotFound):
                self.op(name, data, self.stranger_token)
        for name, data in (("decide", {"id": made["id"], "accept": True}), ("remove", {"id": made["id"]})):
            with self.subTest(op=name), self.assertRaises(NotFound):
                self.op(name, data, self.stranger_token)

    def test_a_link_into_another_place_shows_only_to_those_who_may_see_both(self):
        far, theirs = self.document(self.b, "Their policy", "Fire drills")
        with self.assertRaises(NotFound):
            self.link("cites", self.ids["Fire"], theirs["Fire drills"])
        self.grants.grant(self.writer, READ, self.b)
        made = self.link("cites", self.ids["Fire"], theirs["Fire drills"])
        self.assertEqual(made["to"]["title"], "Fire drills")
        self.link("related", self.ids["Fire"], self.ids["Exits"])
        self.assertEqual(len(self.listed(self.ids["Fire"])), 2)
        self.assertEqual([x["to"]["title"] for x in self.listed(self.ids["Fire"], self.reader_token)], ["Exits"])
        mapped = self.op("map", {"type": ITEM, "id": self.ids["Fire"]}, self.reader_token)
        self.assertEqual(sorted(n["title"] for n in mapped["nodes"]), ["Exits", "Fire"])
        self.assertEqual(len(mapped["links"]), 1)

    def test_the_map_goes_out_step_by_step(self):
        ids = self.ids
        self.link("supports", ids["Safety"], ids["Fire"])
        self.link("supports", ids["Fire"], ids["Exits"])
        self.link("supports", ids["Exits"], ids["Water"])
        asked = self.link("related", ids["Safety"], ids["Water"], token=self.reader_token)

        def titles(depth, **extra):
            found = self.op("map", {"type": ITEM, "id": ids["Safety"], "depth": depth, **extra})
            return sorted((n["step"], n["title"]) for n in found["nodes"]), len(found["links"]), found["cut"]

        self.assertEqual(titles(1), ([(0, "Safety"), (1, "Fire")], 1, False))
        self.assertEqual(titles(3), ([(0, "Safety"), (1, "Fire"), (2, "Exits"), (3, "Water")], 3, False))
        self.assertEqual(titles(1, suggested=True), ([(0, "Safety"), (1, "Fire"), (1, "Water")], 2, False))
        self.assertEqual(titles(2, kinds=["related"], suggested=True), ([(0, "Safety"), (1, "Water")], 1, False))
        self.wrong({"depth": "links_too_deep"}, "map", {"type": ITEM, "id": ids["Safety"], "depth": 4})
        self.assertEqual(asked["status"], "suggested")

    def test_the_map_has_the_links_between_its_outermost_things(self):
        ids = self.ids
        for a, b in (("Safety", "Fire"), ("Safety", "Exits"), ("Fire", "Exits"), ("Exits", "Water")):
            self.link("supports", ids[a], ids[b])
        found = self.op("map", {"type": ITEM, "id": ids["Safety"]})
        self.assertEqual((len(found["nodes"]), len(found["links"])), (3, 3))


class Owners(LinksTestCase):
    def test_removing_a_document_takes_the_links_of_it_and_its_items(self):
        other, theirs = self.document(self.a, "Old handbook", "Rules")
        self.link("cites", self.ids["Fire"], theirs["Rules"])
        self.op("create", {"kind": "replaces", "from_type": REPO, "from_id": self.doc, "to_type": REPO,
                           "to_id": other})
        self.link("related", self.ids["Fire"], self.ids["Exits"])
        token = self.staff_token(self.a)
        with self.captureOnCommitCallbacks(execute=True):
            self.call("versions.repository.archive", {"id": other, "archived": True}, token=token, container=self.a)
            self.call("versions.repository.remove", {"id": other}, token=token, container=self.a)
        with self.captureOnCommitCallbacks(execute=True):
            deliver()
        self.assertEqual(sorted((x.from_id, x.to_id) for x in Link.objects.all()),
                         [(self.ids["Fire"], self.ids["Exits"])])

    def test_a_package_forgets_a_thing_and_its_links_go(self):
        self.link("related", self.ids["Fire"], self.ids["Exits"])
        ctx = Context(actor=self.writer, container=self.a, request_id=new_id(), now=timezone.now())
        self.assertEqual(links.forget(ctx, ITEM, self.ids["Exits"]), 1)
        self.assertFalse(Link.objects.exists())

    def test_what_is_kept_about_a_person_can_be_read_and_forgotten(self):
        asked = self.link("cites", self.ids["Water"], self.ids["Safety"], token=self.reader_token)
        self.op("decide", {"id": asked["id"], "accept": True})
        ctx = Context(actor=self.reader, container=self.a, request_id=new_id(), now=timezone.now())
        kept = personal.export(ctx, self.reader.id)
        self.assertEqual([(x["kind"], x["made"], x["decided"]) for x in kept], [("cites", True, False)])
        self.assertEqual(personal.forget(ctx, self.reader.id), 1)
        self.assertEqual(personal.export(ctx, self.reader.id), [])
        self.assertEqual(Link.objects.get().decided_by, self.writer.id)


class OtherThings(LinksTestCase):
    """A package that plugs in its own things: notes anyone may see, which only their author may change."""

    def test_things_of_any_package_can_be_linked_to_items(self):
        test = self

        @plugin("test_notes")
        class Notes(End):
            type = "test.note"
            notes = {"n1": test.reader.id}

            def place(self, ctx: Any, thing_id: str):
                return test.b.id if thing_id in self.notes else None

            def can_see(self, ctx: Any, thing_id: str) -> bool:
                return thing_id in self.notes

            def can_link(self, ctx: Any, thing_id: str) -> bool:
                return self.notes.get(thing_id) == ctx.actor.id

            def about(self, ctx: Any, thing_ids: list[str]):
                return {i: {"title": f"Note {i}"} for i in thing_ids if i in self.notes}

        stack = ExitStack()
        stack.enter_context(types.use("test", TypeSpec("test.note"), implements={"test.note": ["links.end"]}))
        stack.enter_context(registry.use("links.end", Notes(), Repositories(), Items()))
        self.addCleanup(stack.close)
        mine = self.op("create", {"kind": "supports", "from_type": "test.note", "from_id": "n1", "to_type": ITEM,
                                  "to_id": self.ids["Fire"]}, self.reader_token)
        self.assertEqual((mine["status"], mine["place"], mine["from"]["title"]), ("confirmed", str(self.b.id),
                                                                                  "Note n1"))
        theirs = self.op("create", {"kind": "cites", "from_type": "test.note", "from_id": "n1", "to_type": ITEM,
                                    "to_id": self.ids["Exits"]})
        self.assertEqual(theirs["status"], "suggested")
        self.assertEqual(len(self.listed(self.ids["Fire"], self.reader_token)), 1)


class Domain(SimpleTestCase):
    def test_refusals_carry_their_code(self):
        self.assertEqual(Refused("links_circle").code, "links_circle")


class AtOnce(TransactionTestCase):
    """People linking the same things at the same moment."""

    def together(self, kind, pairs):
        key = uuid4()
        place = ContainerRef(id=key, kind="organisation", path=(key,), boundary=key)

        @plugin("test_things")
        class Things(End):
            type = "test.thing"

            def place(self, ctx: Any, thing_id: str):
                return key

            def can_see(self, ctx: Any, thing_id: str) -> bool:
                return True

            can_link = can_see

        barrier, out = threading.Barrier(len(pairs)), []

        def run(a, b):
            ctx = Context(actor=ActorRef(uuid4(), "person"), container=place, request_id=new_id(), now=timezone.now())
            try:
                barrier.wait(10)
                with transaction.atomic():
                    links.create(ctx, kind, "test.thing", a, "test.thing", b)
                out.append("made")
            except Conflict as exc:
                out.append(exc.code)
            except Exception as exc:
                out.append(repr(exc))
            finally:
                connection.close()

        with types.use("test", TypeSpec("test.thing"), implements={"test.thing": ["links.end"]}), \
                registry.use("links.end", Things()):
            threads = [threading.Thread(target=run, args=pair) for pair in pairs]
            for x in threads:
                x.start()
            for x in threads:
                x.join(30)
        return sorted(out)

    def test_no_circle_closes_when_its_links_are_made_together(self):
        for n in range(5):
            ring = [f"{n}.{x}" for x in "abcd"]
            out = self.together("replaces", list(zip(ring, ring[1:] + ring[:1], strict=True)))
            self.assertEqual(out, ["links_circle", "made", "made", "made"])

    def test_a_link_that_reads_both_ways_is_made_once(self):
        for n in range(5):
            self.assertEqual(self.together("related", [(f"{n}.a", f"{n}.b"), (f"{n}.b", f"{n}.a")]),
                             ["links_already", "made"])
