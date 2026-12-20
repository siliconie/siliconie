import hashlib
import io
import random
from contextlib import ExitStack
from uuid import UUID, uuid4

from django.test import SimpleTestCase

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, TypeSpec, plugin, registry, types
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.forks.application import personal
from siliconie.forks.domain import licences
from siliconie.forks.domain.errors import Rejected
from siliconie.forks.interface import api as forks
from siliconie.forks.models import Fork, Import, Offer, Sent, Twin
from siliconie.storage.interface import api as storage
from siliconie.storage.interface.providers import Missing, Provider, Stored
from siliconie.storage.models import File
from siliconie.versions.infrastructure.documents import Document
from siliconie.versions.interface import api as versions
from siliconie.versions.interface.api import ItemType, Kind
from support import ForksTestCase


class Course(Kind):
    type = "test.course"
    label = "Course"
    managed = True
    items = (ItemType("unit", under=("",)),)


@plugin("memory", default=True)
class Memory(Provider):
    label = "Memory"

    def __init__(self):
        self.kept = {}

    def ready(self, ctx):
        return True

    def put(self, ctx, key, stream, content_type, max_bytes):
        body = stream.read()
        self.kept[key] = body
        return Stored(len(body), hashlib.sha256(body).hexdigest())

    def open(self, ctx, key):
        if key not in self.kept:
            raise Missing()
        return io.BytesIO(self.kept[key])

    def size(self, ctx, key):
        return len(self.kept[key]) if key in self.kept else None

    def delete(self, ctx, key):
        self.kept.pop(key, None)


class Layers(LayerTests):
    package = "siliconie.forks"


class Attacks(AttackTests):
    packages = ["forks"]


class Licences(SimpleTestCase):
    def refused(self, code, licence, *sources):
        with self.assertRaises(Rejected) as caught:
            licences.allowed(licence, sources)
        self.assertEqual(caught.exception.code, code)

    def test_work_keeps_to_the_terms_of_what_it_stands_on(self):
        for licence, source in (("cc-by-sa", "cc-by-sa"), ("cc-by-nc", "cc-by"), ("reserved", "cc0"), ("cc-by", "cc0"),
                                ("cc-by-nc-sa", "cc-by-nc"), ("own", "cc-by"), ("reserved", "own")):
            licences.allowed(licence, [source])
        self.refused("forks_licence_must_stay", "cc-by", "cc-by-sa")
        self.refused("forks_licence_must_stay", "cc-by", "own")
        self.refused("forks_licence_no_trade", "cc-by", "cc-by-nc")
        self.refused("forks_licence_no_trade", "cc-by", "cc0", "cc-by-nc")
        self.refused("unknown", "mit")


class Case(ForksTestCase):
    """Boss has a handbook with sections A, B and C. Ann runs another place, and may read nothing in Boss's."""

    def setUp(self):
        super().setUp()
        self.memory = Memory()
        stack = ExitStack()
        stack.enter_context(types.use("test", TypeSpec("test.course", extends="versions.repository")))
        stack.enter_context(registry.use("versions.kind", Course(), Document()))
        stack.enter_context(registry.use("storage.provider", self.memory))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.home = self.owner("Boss")
        self.ann, self.ann_token, self.away = self.owner("Ann")
        self.repo = self.b("versions.repository.create", title="Handbook")["id"]
        made = self.b("versions.save", repository=self.repo, seen=None, changes=[
            {"op": "add", "type": "section", "title": x, "body": f"{x}1\n{x}2\n{x}3", "ref": x} for x in "ABC"])
        self.ids = made["added"]
        self.offer()

    def b(self, operation, **data):
        return self.call(operation, data, token=self.boss_token, container=self.home["id"], audience="manage")

    def a(self, operation, **data):
        return self.call(operation, data, token=self.ann_token, container=self.away["id"], audience="manage")

    def offer(self, who="everyone", licence="cc-by", **more):
        return self.b("forks.offer.set", repository=self.repo, who=who, licence=licence, **more)

    def copy(self, **more):
        return self.a("forks.copy", repository=self.repo, **more)["repository"]

    def refused(self, code, fn, *args, error=Conflict, **more):
        with self.assertRaises(error) as caught:
            fn(*args, **more)
        self.assertEqual(caught.exception.code, code)

    def wrong(self, fields, fn, *args, **more):
        with self.assertRaises(Invalid) as caught:
            fn(*args, **more)
        self.assertEqual(caught.exception.fields, fields)

    def tree(self, who, repo):
        return who("versions.tree", repository=repo)

    def head(self, who, repo):
        return self.tree(who, repo)["revision"]["id"]

    def item(self, who, repo, title):
        return next(x["id"] for x in self.tree(who, repo)["items"] if x["title"] == title)

    def said(self, who, repo, title):
        return who("versions.item.show", repository=repo, items=[self.item(who, repo, title)])["items"][0]["content"]

    def titles(self, who, repo):
        return [x["title"] for x in self.tree(who, repo)["items"]]

    def save(self, who, repo, *changes):
        return who("versions.save", repository=repo, seen=self.head(who, repo), changes=list(changes))

    def edit(self, who, repo, item, /, **new):
        return self.save(who, repo, {"op": "update", "item": self.item(who, repo, item), **new})

    def add(self, who, repo, title, /, **more):
        return self.save(who, repo, {"op": "add", "type": "section", "title": title, **more})

    def update(self, repo, **more):
        seen = self.a("forks.preview", repository=repo, **more)
        return self.a("forks.update", repository=repo, source_seen=seen["source"]["head"],
                      target_seen=seen["target"]["head"], **more)["revision"]

    def send(self, repo, title="Better", **more):
        return self.a("forks.send", repository=repo, title=title, seen=self.head(self.a, repo), **more)

    def accept(self, sent):
        shown = self.b("proposals.show", id=sent["proposal"])
        return self.b("proposals.accept", id=sent["proposal"], source_seen=shown["source"]["head"],
                      target_seen=shown["target"]["head"])


class Copying(Case):
    def test_a_copy_has_the_work_its_origin_and_its_licence(self):
        seen = self.a("forks.original.show", repository=self.repo)
        self.assertEqual((seen["title"], seen["items"], seen["licence"]["key"]), ("Handbook", 3, "cc-by"))
        made = self.a("forks.copy", repository=self.repo, title="Ours")
        repo = made["repository"]
        self.assertEqual(self.titles(self.a, repo), ["A", "B", "C"])
        self.assertFalse({x["id"] for x in self.tree(self.a, repo)["items"]} & set(self.ids.values()))
        self.assertEqual((made["original"], made["credits"][0]["title"], made["credits"][0]["licence"]["key"],
                          made["fetched"]["number"]), (self.repo, "Handbook", "cc-by", 1))
        self.assertEqual(self.a("versions.history", repository=repo)["items"][0]["how"], "copy")
        self.assertEqual(self.a("forks.offer.show", repository=repo)["who"], "nobody")
        self.assertEqual(self.b("forks.offer.show", repository=self.repo)["copies"], 1)
        self.assertEqual([x["repository"] for x in self.a("forks.list")["items"]], [repo])
        self.assertEqual(self.b("forks.list")["items"], [])

    def test_only_those_it_is_offered_to_may_copy_it(self):
        self.offer(who="nobody")
        self.refused("no_such_original", self.copy, error=NotFound)
        self.refused("no_such_original", self.a, "forks.original.show", repository=str(uuid4()), error=NotFound)
        self.offer(who="readers")
        self.refused("no_such_original", self.copy, error=NotFound)
        self.join(self.ann, self.home)
        self.b("authority.role.create", code="reader", label="Reader", audience="manage", permissions=["versions.read"])
        self.grant_command(self.ann, "reader", self.home["id"])
        self.copy()
        self.assertIsNotNone(self.b("forks.copy", repository=self.repo))  # those of the place always may
        _, token = self.person("Stranger")
        with self.assertRaises(Forbidden):
            self.call("forks.copy", {"repository": self.repo}, token=token, container=self.away["id"],
                      audience="manage")

    def test_terms_must_make_sense(self):
        self.wrong({"licence": "forks_licence_forbids_changes"}, self.offer, licence="reserved")
        self.wrong({"licence": "forks_licence_forbids_changes"}, self.offer, licence="cc-by-nd")
        self.wrong({"licence": "unknown"}, self.offer, licence="mit")
        self.wrong({"who": "unknown"}, self.offer, who="friends")
        self.wrong({"note": "required"}, self.offer, licence="own")
        self.wrong({"note": "too_long"}, self.offer, note="x" * 5001)
        self.offer(licence="own", note="Ask first")
        repo = self.copy()
        self.assertEqual(self.a("forks.offer.show", repository=repo)["licence"]["key"], "reserved")
        self.wrong({"licence": "forks_licence_must_stay"}, self.a, "forks.offer.set", repository=repo, who="everyone",
                   licence="cc0")

    def test_a_copy_of_a_copy_names_everyone_and_keeps_every_term(self):
        self.offer(licence="cc-by-sa", attribution="The Boss team")
        self.wrong({"licence": "forks_licence_must_stay"}, self.copy, licence="cc-by")
        repo = self.copy(title="Second")
        self.a("forks.offer.set", repository=repo, who="everyone", licence="cc-by-sa")
        again = self.b("forks.copy", repository=repo)
        self.assertEqual([(x["title"], x["attribution"]) for x in again["credits"]],
                         [("Second", ""), ("Handbook", "The Boss team")])
        self.wrong({"licence": "forks_licence_must_stay"}, self.b, "forks.offer.set", repository=again["repository"],
                   who="everyone", licence="cc0")

    def test_an_earlier_revision_but_not_somebodys_draft(self):
        first = self.head(self.b, self.repo)
        self.edit(self.b, self.repo, "A", title="Apple")
        repo = self.copy(at=first)
        self.assertEqual(self.titles(self.a, repo), ["A", "B", "C"])
        self.assertIsNotNone(self.a("forks.news", repository=repo)["changes"])
        line = self.b("versions.branch.create", repository=self.repo, name="draft")
        made = self.b("versions.save", repository=self.repo, branch=line["id"], seen=line["head"], changes=[
            {"op": "add", "type": "section", "title": "Secret"}])
        self.wrong({"at": "forks_not_on_main"}, self.copy, at=made["revision"]["id"])

    def test_nothing_to_copy(self):
        empty = self.b("versions.repository.create", title="Empty")["id"]
        self.b("forks.offer.set", repository=empty, who="everyone", licence="cc0")
        self.refused("forks_nothing_to_copy", self.a, "forks.copy", repository=empty)

    def test_erased_texts_are_not_brought_along(self):
        said = self.tree(self.b, self.repo)["items"][0]["content"]
        self.edit(self.b, self.repo, "A", body="Clean")
        self.b("versions.content.erase", repository=self.repo, content=said)
        repo = self.copy()
        self.assertEqual(self.said(self.a, repo, "A")["body"], "Clean")
        said = self.tree(self.b, self.repo)["items"][1]["content"]
        self.b("versions.content.erase", repository=self.repo, content=said)
        self.refused("forks_erased", self.copy)


class Updating(Case):
    def test_what_both_changed_is_merged_and_what_collides_is_settled(self):
        repo = self.copy()
        self.assertIsNone(self.a("forks.news", repository=repo)["changes"])
        self.edit(self.b, self.repo, "A", title="Apple")
        self.edit(self.b, self.repo, "B", title="Banana")
        self.add(self.b, self.repo, "D", parent=self.ids["A"])
        self.edit(self.a, repo, "C", title="Cherry")
        self.edit(self.a, repo, "B", title="Bread")
        self.assertIsNotNone(self.a("forks.news", repository=repo)["changes"])
        self.assertEqual(self.a("forks.fetch", repository=repo)["fetched"]["number"], 4)
        self.assertEqual(self.titles(self.a, repo), ["A", "Bread", "Cherry"])  # fetching changes nothing
        clash = self.a("forks.preview", repository=repo)
        self.assertEqual(len(clash["conflicts"]), 1)
        self.refused("merging_unsettled", self.update, repo)
        item = self.item(self.a, repo, "Bread")
        self.update(repo, settled=[{"item": item, "part": "title", "take": "source"}])
        self.assertEqual(self.titles(self.a, repo), ["Apple", "D", "Banana", "Cherry"])
        self.refused("merging_nothing_new", self.update, repo)

    def test_only_some_of_it(self):
        repo = self.copy()
        self.edit(self.b, self.repo, "A", title="Apple")
        self.edit(self.b, self.repo, "B", title="Banana")
        self.a("forks.fetch", repository=repo)
        self.update(repo, items=[self.item(self.a, repo, "B")])
        self.assertEqual(self.titles(self.a, repo), ["A", "Banana", "C"])
        self.update(repo)
        self.assertEqual(self.titles(self.a, repo), ["Apple", "Banana", "C"])

    def test_fetching_twice_or_back_to_what_it_was(self):
        repo = self.copy()
        first = self.head(self.b, self.repo)
        self.a("forks.fetch", repository=repo)
        self.assertEqual(Import.objects.count(), 1)
        self.edit(self.b, self.repo, "A", title="Apple")
        self.b("versions.restore", repository=self.repo, revision=first, seen=self.head(self.b, self.repo))
        self.assertEqual(self.a("forks.fetch", repository=repo)["fetched"]["number"], 3)
        self.assertIsNone(self.a("forks.news", repository=repo)["changes"])
        self.edit(self.a, repo, "B", title="Bread")
        self.accept(self.send(repo))
        self.assertEqual(self.titles(self.b, self.repo), ["A", "Bread", "C"])

    def test_an_offer_that_ended_leaves_the_copy_alone(self):
        repo = self.copy()
        self.edit(self.b, self.repo, "A", title="Apple")
        self.offer(who="nobody")
        for operation in ("news", "fetch"):
            self.refused("forks_original_gone", self.a, f"forks.{operation}", repository=repo)
        self.edit(self.a, repo, "B", title="Bread")
        self.refused("forks_original_gone", self.send, repo)
        self.b("versions.repository.archive", id=self.repo)
        self.b("versions.repository.remove", id=self.repo)
        self.assertEqual(self.titles(self.a, repo), ["A", "Bread", "C"])
        self.assertEqual(self.a("forks.show", repository=repo)["credits"][0]["title"], "Handbook")

    def test_a_closed_branch_is_opened_again(self):
        repo = self.copy()
        line = self.a("forks.show", repository=repo)["branch"]
        self.a("versions.branch.update", repository=repo, id=line, protected=False)
        self.a("versions.branch.update", repository=repo, id=line, closed=True)
        self.a("versions.branch.create", repository=repo, name="original")
        self.edit(self.b, self.repo, "A", title="Apple")
        self.a("forks.fetch", repository=repo)
        self.update(repo)
        self.assertEqual(self.titles(self.a, repo)[0], "Apple")


class Returning(Case):
    def test_changes_go_back_and_the_two_agree_again(self):
        repo = self.copy()
        self.refused("forks_nothing_to_send", self.send, repo)
        self.edit(self.a, repo, "A", title="Apple")
        self.add(self.a, repo, "New", parent=self.item(self.a, repo, "B"))
        self.assertIsNotNone(self.a("forks.changes", repository=repo))
        sent = self.send(repo, description="Clearer")
        self.assertEqual((sent["status"], sent["title"]), ("open", "Better"))
        shown = self.b("proposals.show", id=sent["proposal"])
        self.assertEqual(shown["author"], str(self.ann.id))
        self.accept(sent)
        self.assertEqual(self.titles(self.b, self.repo), ["Apple", "B", "New", "C"])
        self.assertEqual({x: self.item(self.b, self.repo, x) for x in "BC"}, {x: self.ids[x] for x in "BC"})
        self.assertEqual(self.a("forks.sent.list", repository=repo)["items"][0]["status"], "accepted")
        before = self.tree(self.a, repo)["items"]
        self.a("forks.fetch", repository=repo)
        self.assertEqual(self.a("forks.preview", repository=repo)["conflicts"], [])
        self.update(repo)
        self.assertEqual(self.tree(self.a, repo)["items"], before)
        self.refused("forks_nothing_to_send", self.send, repo)

    def test_sending_again_replaces_what_is_waiting(self):
        repo = self.copy()
        self.edit(self.a, repo, "A", title="Apple")
        first = self.send(repo)
        self.b("proposals.review", id=first["proposal"], verdict="changes", note="Say more",
               seen=self.b("proposals.show", id=first["proposal"])["source"]["head"])
        self.assertEqual(self.a("forks.sent.list", repository=repo)["items"][0]["reviews"][0]["note"], "Say more")
        self.edit(self.b, self.repo, "C", title="Cherry")  # the original moved meanwhile
        self.a("forks.fetch", repository=repo)
        self.update(repo)
        self.edit(self.a, repo, "B", title="Bread")
        second = self.send(repo, title="Better still")
        self.assertEqual((second["proposal"], second["title"]), (first["proposal"], "Better still"))
        self.accept(second)
        self.assertEqual(self.titles(self.b, self.repo), ["Apple", "Bread", "Cherry"])
        self.edit(self.a, repo, "Bread", title="Brioche")
        third = self.send(repo)
        self.assertNotEqual(third["proposal"], first["proposal"])
        self.accept(third)
        self.assertEqual(self.titles(self.b, self.repo), ["Apple", "Brioche", "Cherry"])
        self.refused("forks_nothing_to_send", self.send, repo)  # it was all accepted, fetched or not

    def test_part_of_the_changes_after_others_were_accepted(self):
        repo = self.copy()
        self.edit(self.a, repo, "A", title="Apple")
        self.accept(self.send(repo))
        self.edit(self.b, self.repo, "Apple", title="Avocado")
        self.edit(self.a, repo, "B", title="Bread")
        self.edit(self.a, repo, "C", title="Private")
        self.accept(self.send(repo, items=[self.item(self.a, repo, "Bread")]))
        self.assertEqual(self.titles(self.b, self.repo), ["Avocado", "Bread", "C"])
        self.edit(self.a, repo, "Private", title="Cherry")
        self.accept(self.send(repo))
        self.assertEqual(self.titles(self.b, self.repo), ["Avocado", "Bread", "Cherry"])

    def test_sending_the_same_again(self):
        repo = self.copy()
        self.edit(self.a, repo, "A", title="Apple")
        self.send(repo)
        self.assertEqual(self.send(repo, title="In other words")["title"], "In other words")
        self.assertEqual(Sent.objects.count(), 1)

    def test_only_some_changes(self):
        repo = self.copy()
        self.edit(self.a, repo, "A", title="Apple")
        self.edit(self.a, repo, "B", title="Private")
        sent = self.send(repo, items=[self.item(self.a, repo, "Apple")])
        self.accept(sent)
        self.assertEqual(self.titles(self.b, self.repo), ["Apple", "B", "C"])
        self.wrong({"items": "merging_not_changed"}, self.send, repo, items=[self.item(self.a, repo, "C")])

    def test_an_update_not_taken_in_is_not_undone_by_sending(self):
        repo = self.copy()
        self.edit(self.b, self.repo, "A", title="Apple")
        self.edit(self.b, self.repo, "C", title="Cherry")
        self.a("forks.fetch", repository=repo)
        self.update(repo, items=[self.item(self.a, repo, "C")])
        self.edit(self.a, repo, "B", title="Bread")
        self.accept(self.send(repo))
        self.assertEqual(self.titles(self.b, self.repo), ["Apple", "Bread", "Cherry"])

    def test_who_may_send_and_take_back(self):
        repo = self.copy()
        self.edit(self.a, repo, "A", title="Apple")
        self.offer(returns=False)
        self.refused("forks_no_returns", self.send, repo)
        self.offer()
        seen = self.head(self.a, repo)
        self.edit(self.a, repo, "B", title="Bread")
        self.refused("versions_out_of_date", self.a, "forks.send", repository=repo, title="T", seen=seen)
        sent = self.send(repo)
        self.refused("no_such_repository", self.b, "forks.sent.withdraw", id=sent["id"], error=NotFound)
        self.offer(who="nobody")
        self.a("forks.sent.withdraw", id=sent["id"])
        self.assertEqual(self.a("forks.sent.list", repository=repo)["items"][0]["status"], "withdrawn")

    def test_refusing_leaves_the_copy_free_to_try_again(self):
        repo = self.copy()
        self.edit(self.a, repo, "A", title="Apple")
        sent = self.send(repo)
        self.b("proposals.refuse", id=sent["proposal"], note="No")
        self.assertEqual(self.a("forks.sent.list", repository=repo)["items"][0]["note"], "No")
        self.assertNotEqual(self.send(repo)["proposal"], sent["proposal"])

    def test_the_same_place(self):
        repo = self.b("forks.copy", repository=self.repo)["repository"]
        self.edit(self.b, repo, "A", title="Apple")
        self.offer(who="nobody")
        sent = self.b("forks.send", repository=repo, title="T", seen=self.head(self.b, repo))
        self.accept(sent)
        self.assertEqual(self.titles(self.b, self.repo)[0], "Apple")

    def test_random_work_on_both_sides_ends_the_same(self):
        for seed in range(6):
            with self.subTest(seed=seed):
                self.both_sides(random.Random(seed))

    def both_sides(self, rng):
        repo = self.copy()

        def work(who, key, tag):
            for n in range(rng.randint(1, 3)):
                items = self.tree(who, key)["items"]
                pick = rng.choice(items)
                how = rng.choice(("add", "add", "move", "body", "remove"))
                if how == "add":
                    self.add(who, key, f"{tag}{n}", parent=rng.choice([None, pick["id"]]))
                elif how == "remove":
                    if len(items) > 3:
                        self.save(who, key, {"op": "remove", "item": pick["id"], "children": "keep"})
                elif how == "move":
                    self.save(who, key, {"op": "move", "item": pick["id"], "parent": None}) if pick["parent"] else None
                else:
                    self.save(who, key, {"op": "update", "item": pick["id"], "body": f"{tag}{n}"})

        def take():
            self.a("forks.fetch", repository=repo)
            settled = []
            try:
                while (seen := self.a("forks.preview", repository=repo, settled=settled))["open"]:
                    settled += [{"item": c["item"], "part": c["part"], "take": "source"}
                                for c in seen["conflicts"] if not c["take"]]
                self.update(repo, settled=settled)
            except Conflict as exc:
                self.assertEqual(exc.code, "merging_nothing_new")

        def said(who, key):
            out = []
            for x in self.tree(who, key)["items"]:
                shown = who("versions.item.show", repository=key, items=[x["id"]])["items"][0]
                out.append((x["title"], x["depth"], shown["content"]["body"]))
            return sorted(out)

        for turn in range(5):
            work(self.b, self.repo, f"b{turn}-")
            work(self.a, repo, f"a{turn}-")
            take()
            try:
                self.accept(self.send(repo, title=f"Turn {turn}"))
            except Conflict as exc:
                self.assertEqual(exc.code, "forks_nothing_to_send")
            take()
            self.assertEqual(said(self.a, repo), said(self.b, self.repo))


class Files(Case):
    def upload(self, who, repo, title, body, name="plan.txt"):
        place, person = (self.home, self.boss) if who == self.b else (self.away, self.ann)
        made = who("versions.file.upload", name=name, content_type="text/plain", size=len(body))
        file_id = made["file"]["id"]
        f = File.objects.get(id=file_id)
        self.memory.kept[f.key] = body
        with system_context(UUID(place["id"])) as ctx:
            storage.finish(ctx, UUID(file_id))
        item = self.item(who, repo, title)
        now_ = self.said(who, repo, title)["fields"].get("attachments", [])
        self.save(who, repo, {"op": "update", "item": item, "fields": {"attachments": [*now_, file_id]}})
        return file_id

    def attached(self, who, repo, title):
        return self.said(who, repo, title)["fields"].get("attachments", [])

    def test_files_go_along_both_ways_once(self):
        theirs = self.upload(self.b, self.repo, "A", b"drawing")
        repo = self.copy()
        ours = self.attached(self.a, repo, "A")
        self.assertNotEqual(ours, [theirs])
        kept = File.objects.get(id=ours[0])
        self.assertEqual((str(kept.container_id), kept.name, self.memory.kept[kept.key]),
                         (self.away["id"], "plan.txt", b"drawing"))
        mine = self.upload(self.a, repo, "A", b"better drawing", "better.txt")
        self.accept(self.send(repo))
        back = self.attached(self.b, self.repo, "A")
        self.assertEqual(back[0], theirs)
        self.assertEqual(self.memory.kept[File.objects.get(id=back[1]).key], b"better drawing")
        count = File.objects.count()
        self.a("forks.fetch", repository=repo)
        self.update(repo)
        self.assertEqual(self.attached(self.a, repo, "A"), [ours[0], mine])
        self.assertEqual(File.objects.count(), count)


class Keeping(Case):
    def test_kinds_of_their_own_package_go_through_the_api(self):
        boss, ann = self.ctx(self.boss, self.home["id"]), self.ctx(self.ann, self.away["id"])
        course = versions.create(boss, "test.course", "Course")["id"]
        versions.save(boss, course, [{"op": "add", "type": "unit", "title": "One"}])
        self.refused("no_such_repository", self.b, "forks.offer.set", repository=str(course), who="everyone",
                     licence="cc0", error=NotFound)
        forks.set_offer(boss, course, who="everyone", licence="cc0")
        self.refused("no_such_original", self.a, "forks.copy", repository=str(course), error=NotFound)
        made = forks.copy(ann, course, subject_type="test.lesson", subject_id="7")
        self.assertEqual(versions.about(ann, "test.lesson", "7")[0]["id"], made["repository"])
        self.assertEqual(self.a("forks.list")["items"], [])
        self.refused("no_such_repository", self.a, "forks.show", repository=str(made["repository"]), error=NotFound)

    def test_another_place_sees_nothing_of_a_copy(self):
        repo = self.copy()
        for operation in ("show", "news", "fetch", "preview", "changes", "sent.list", "offer.show"):
            with self.assertRaises(NotFound):
                self.b(f"forks.{operation}", repository=repo)
        self.refused("no_such_fork", self.b, "forks.show", repository=self.repo, error=NotFound)

    def test_removing_a_copy_forgets_where_it_came_from(self):
        repo = self.copy()
        self.edit(self.a, repo, "A", title="Apple")
        self.send(repo)
        self.a("versions.repository.archive", id=repo)
        self.a("versions.repository.remove", id=repo)
        self.assertEqual([m.objects.count() for m in (Fork, Import, Twin, Sent, Offer)], [0, 0, 0, 0, 1])
        self.assertEqual(self.titles(self.b, self.repo), ["A", "B", "C"])

    def test_personal_data(self):
        repo = self.copy()
        self.edit(self.a, repo, "A", title="Apple")
        self.send(repo)
        with system_context(self.root.id) as ctx:
            self.assertEqual(len(personal.export(ctx, self.ann.id)), 3)
            personal.forget(ctx, self.ann.id)
            self.assertEqual(personal.export(ctx, self.ann.id), [])
        self.assertIsNone(self.a("forks.show", repository=repo)["created_by"])
