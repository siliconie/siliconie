import threading
from contextlib import ExitStack
from datetime import timedelta
from uuid import uuid4

from django.db import connection, transaction
from django.test import SimpleTestCase, TransactionTestCase
from django.utils import timezone

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, TypeSpec, Unauthenticated, deliver, new_id
from siliconie.kernel import plugin, registry, types
from siliconie.kernel.context import ActorRef, ContainerRef, Context
from siliconie.kernel.contracts.core import Entitlements
from siliconie.kernel.pipeline import Request, execute
from siliconie.kernel.refs import ANONYMOUS, SYSTEM
from siliconie.kernel.testing import AttackTests, KernelTestCase, LayerTests

from siliconie.sharing.application import personal
from siliconie.sharing.domain import entities as e
from siliconie.sharing.domain import rules
from siliconie.sharing.domain.errors import Rejected
from siliconie.sharing.interface import api as sharing
from siliconie.sharing.interface.manage import MANAGE
from siliconie.sharing.interface.member import USE
from siliconie.sharing.interface.public import OPEN
from siliconie.sharing.interface.subjects import Subject
from siliconie.sharing.models import Share
from siliconie.storage.interface.providers import Provider

DOC, ITEM = "versions.repository", "versions.item"
VERSIONS = ["versions.read", "versions.write", "versions.manage"]


@plugin("memory", default=True)
class Memory(Provider):
    """Says it keeps every file."""

    label = "Memory"

    def ready(self, ctx):
        return True

    def size(self, ctx, key):
        return 9


class Layers(LayerTests):
    package = "siliconie.sharing"


class Attacks(AttackTests):
    packages = ["sharing"]


class Rules(SimpleTestCase):
    def test_a_share_always_ends_and_not_too_late(self):
        now = timezone.now()
        self.assertEqual(rules.ends(None, now, 365), now + timedelta(days=e.USUAL_DAYS))
        self.assertEqual(rules.ends(None, now, 7), now + timedelta(days=7))
        for bad in (now, now - timedelta(days=1), now + timedelta(days=8), (now + timedelta(days=1)).replace(
                tzinfo=None)):
            with self.subTest(bad=bad), self.assertRaises(Rejected):
                rules.ends(bad, now, 7)

    def test_only_a_whole_token_has_a_hash(self):
        token = rules.token()
        self.assertEqual(len(rules.digest(token)), 64)
        self.assertEqual(rules.digest(f" {token}\n"), rules.digest(token))
        for bad in ("", None, token[:-1], token + "x", "é" * 43, "a b" * 14 + "a"):
            self.assertIsNone(rules.digest(bad))

    def test_the_token_is_kept_out_of_what_a_browser_sends(self):
        self.assertEqual(rules.address("https://a.example/shared/", "T"), "https://a.example/shared#T")
        self.assertEqual(rules.address("", "T"), "")


class SharingTestCase(KernelTestCase):
    """A handbook of the place: Safety with Fire and Exits under it, then Pay. The boss manages documents, the writer
    writes them. The app's own place is where holders ask from."""

    def setUp(self):
        super().setUp()
        stack = ExitStack()
        stack.enter_context(registry.use("storage.provider", Memory()))
        self.addCleanup(stack.close)
        self.place, self.app, self.other = self.directory.add(), self.directory.add(), self.directory.add()
        self.boss_token, self.boss = self.person([USE, MANAGE, *VERSIONS])
        self.writer_token, self.writer = self.person([USE, *VERSIONS[:2]])
        self.doc = str(self.versions("repository.create", {"title": "Handbook", "description": "For staff"})["id"])
        made = self.save({"op": "add", "type": "section", "title": "Safety", "body": "Be safe", "ref": "Safety"},
                         {"op": "add", "type": "section", "title": "Fire", "body": "Get out", "ref": "Fire",
                          "parent": "Safety"},
                         {"op": "add", "type": "section", "title": "Exits", "body": "Two", "ref": "Exits",
                          "parent": "Safety"},
                         {"op": "add", "type": "section", "title": "Pay", "body": "Monthly", "ref": "Pay"})
        self.first, self.ids = str(made["revision"]["id"]), {k: str(v) for k, v in made["added"].items()}

    def person(self, permissions, place=None):
        token, actor = self.auth.issue()
        for p in permissions:
            self.grants.grant(actor, p, place or self.place)
        self.grants.grant(actor, OPEN, self.app)
        return token, actor

    def versions(self, name, data, token=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.call(f"versions.{name}", data, token=token or self.boss_token, container=self.place).data

    def save(self, *changes, **extra):
        found = self.versions("repository.show", {"id": self.doc})
        seen = extra.pop("seen", None)
        if seen is None and found["revisions"]:
            seen = str(self.versions("tree", {"repository": self.doc})["revision"]["id"])
        return self.versions("save", {"repository": self.doc, "seen": seen, "changes": list(changes), **extra})

    def op(self, name, data=None, token=None, place=None):
        return self.call(f"sharing.{name}", data or {}, token=token or self.boss_token,
                         container=place or self.place).data

    def share(self, type_=DOC, thing=None, token=None, **extra):
        return self.op("create", {"type": type_, "id": thing or self.doc, **extra}, token)

    def held(self, name, link, token=None, **extra):
        """As a holder: in the app's place, with nothing but the link."""
        data = {"token": link, **extra}
        return self.call(f"sharing.{name}", data, token=token or self.stranger, container=self.app).data

    @property
    def stranger(self):
        return self.person([])[0]

    def refused(self, code, name, link, kind=Conflict, **extra):
        with self.assertRaises(kind) as caught:
            self.held(name, link, **extra)
        self.assertEqual(caught.exception.code, code)

    def setting(self, key, value):
        request = Request(operation="kernel.settings.set", input={"key": key, "value": value}, container=self.place.id)
        for permission in ("kernel.settings.change", MANAGE):
            self.grants.grant(SYSTEM, permission, self.place)
        execute(request, system=True)

    def later(self, **ago):
        Share.objects.update(ends_at=timezone.now() - timedelta(**ago))


class Opening(SharingTestCase):
    def test_whoever_holds_the_link_reads_the_document_and_nothing_about_people(self):
        made = self.share(note="For the auditor")
        seen = self.held("open", made["token"])
        view = seen["view"]
        self.assertEqual((view["title"], view["description"]), ("Handbook", "For staff"))
        self.assertEqual([(x["title"], x["depth"]) for x in view["items"]],
                         [("Safety", 1), ("Fire", 2), ("Exits", 2), ("Pay", 1)])
        parts = self.held("read", made["token"], parts=[self.ids["Fire"], self.ids["Pay"]])["parts"]
        self.assertEqual([(x["title"], x["body"]) for x in parts], [("Fire", "Get out"), ("Pay", "Monthly")])
        told = str(seen) + str(parts)
        for hidden in (str(self.boss.id), str(self.place.id), "auditor"):
            self.assertNotIn(hidden, told)
        shown = self.op("list", {"type": DOC, "id": self.doc})["items"][0]
        self.assertEqual((shown["opens"], shown["status"], shown["thing"]["title"]), (1, "live", "Handbook"))
        self.assertIsNotNone(shown["opened_at"])

    def test_a_link_to_a_section_shows_it_with_what_is_under_it_and_nothing_else(self):
        link = self.share(ITEM, self.ids["Safety"])["token"]
        view = self.held("open", link)["view"]
        self.assertEqual([(x["title"], x["depth"], x["parent"]) for x in view["items"]], [
            ("Safety", 1, None), ("Fire", 2, self.ids["Safety"]), ("Exits", 2, self.ids["Safety"])])
        self.assertEqual((view["title"], view["description"]), ("Safety", ""))
        self.held("read", link, parts=[self.ids["Exits"]])
        for other in (self.ids["Pay"], str(uuid4()), "nothing"):
            self.refused("no_such_shared_part", "read", link, NotFound, parts=[other])
        under = self.share(ITEM, self.ids["Fire"])["token"]
        self.assertIsNone(self.held("open", under)["view"]["items"][0]["parent"])
        self.refused("no_such_shared_part", "read", under, NotFound, parts=[self.ids["Safety"]])

    def test_it_follows_the_latest_or_stays_with_what_was_picked(self):
        latest = self.share()["token"]
        fixed = self.share(options={"at": self.first})["token"]
        gone = self.share(ITEM, self.ids["Fire"])["token"]
        draft = self.versions("branch.create", {"repository": self.doc, "name": "draft"})["id"]
        drafts = self.share(options={"at": str(draft)})["token"]
        self.save({"op": "remove", "item": self.ids["Fire"]}, {"op": "update", "item": self.ids["Pay"],
                                                               "body": "Weekly"})
        self.save({"op": "update", "item": self.ids["Pay"], "body": "Daily"}, branch=str(draft), seen=self.first)

        def pay(link):
            return self.held("read", link, parts=[self.ids["Pay"]])["parts"][0]["body"]

        self.assertEqual((pay(latest), pay(fixed), pay(drafts)), ("Weekly", "Monthly", "Daily"))
        self.assertEqual(len(self.held("open", fixed)["view"]["items"]), 4)
        self.refused("no_such_shared_part", "read", latest, NotFound, parts=[self.ids["Fire"]])
        self.refused("no_such_share_link", "open", gone, NotFound)
        for bad in ({"at": str(uuid4())}, {"at": "x"}, {"who": "me"}, {"at": {"a": 1}}):
            with self.subTest(bad=bad), self.assertRaises(Invalid) as caught:
                self.share(options=bad)
            self.assertEqual(caught.exception.fields, {"options": "versions_share_options"})

    def test_a_file_opens_only_through_a_part_that_names_it(self):
        started = self.versions("file.upload", {"name": "plan.pdf", "content_type": "application/pdf", "size": 9})
        file = str(started["file"]["id"])
        self.save({"op": "update", "item": self.ids["Fire"], "fields": {"attachments": [file]}})
        link = self.share()["token"]
        found = self.held("file", link, part=self.ids["Fire"], file=file)
        self.assertEqual((found["name"], bool(found["url"])), ("plan.pdf", True))
        self.refused("no_such_shared_part", "file", link, NotFound, part=self.ids["Pay"], file=file)
        elsewhere = self.share(ITEM, self.ids["Pay"])["token"]
        self.refused("no_such_shared_part", "file", elsewhere, NotFound, part=self.ids["Fire"], file=file)

    def test_a_link_that_ended_or_was_taken_back_opens_nothing(self):
        made = self.share()
        link, one = made["token"], made["share"]["id"]
        for wrong in ("", "abc", link[:-1] + ("A" if link[-1] != "A" else "B")):
            self.refused("no_such_share_link", "open", wrong, NotFound)
        self.later(minutes=1)
        for name, extra in (("open", {}), ("read", {"parts": [self.ids["Pay"]]}),
                            ("file", {"part": self.ids["Pay"], "file": str(uuid4())})):
            self.refused("sharing_ended", name, link, **extra)
        self.op("change", {"id": one, "ends_at": (timezone.now() + timedelta(days=2)).isoformat()})
        self.held("open", link)
        self.op("revoke", {"id": one})
        self.refused("sharing_revoked", "open", link)
        with self.assertRaises(Conflict):
            self.op("change", {"id": one, "note": "Again"})

    def test_a_link_may_ask_people_to_sign_in(self):
        link = self.share(sign_in=True)["token"]
        self.grants.grant(ANONYMOUS, OPEN, self.app)  # as authority does in an app, for what is public
        with self.assertRaises(Unauthenticated) as caught:
            self.call("sharing.open", {"token": link}, container=self.app)
        self.assertEqual(caught.exception.code, "sign_in_to_open")
        self.held("open", link)
        self.call("sharing.open", {"token": self.share()["token"]}, container=self.app)

    def test_a_closed_unlicensed_or_emptied_place_opens_nothing(self):
        link = self.share()["token"]
        place = self.place.id

        @plugin("test_licence")
        class Without(Entitlements):
            """The thing's place has no licence for sharing; the app's own has."""

            def entitled(self, ctx, operation):
                return ctx.container.id != place

        with registry.use("kernel.entitlements", Without()):
            self.refused("no_such_share_link", "open", link, NotFound)
        self.setting("kernel.packages.disabled", ["sharing"])
        self.refused("no_such_share_link", "open", link, NotFound)
        self.setting("kernel.packages.disabled", [])
        ref = self.directory.containers.pop(self.place.id)
        self.refused("no_such_share_link", "open", link, NotFound)
        self.directory.containers[self.place.id] = ref
        self.held("open", link)

    def test_at_most_so_many_parts_at_once(self):
        with self.assertRaises(Invalid):
            self.held("read", self.share()["token"], parts=[self.ids["Pay"]] * (e.MAX_PARTS + 1))


class Making(SharingTestCase):
    def test_only_those_who_may_share_a_thing_do(self):
        with self.assertRaises(NotFound):
            self.share(token=self.writer_token)
        made = self.share()
        for name, data in (("list", {"type": DOC, "id": self.doc}), ("revoke", {"id": made["share"]["id"]}),
                           ("change", {"id": made["share"]["id"], "note": "x"})):
            with self.subTest(op=name), self.assertRaises(NotFound):
                self.op(name, data, self.writer_token)
        with self.assertRaises(Invalid):
            self.share("nothing.here")
        with self.assertRaises(NotFound):
            self.share(DOC, str(uuid4()))

    def test_a_thing_is_shared_from_its_own_place(self):
        self.grants.grant(self.boss, USE, self.other)
        with self.assertRaises(NotFound):
            self.op("create", {"type": DOC, "id": self.doc}, place=self.other)
        made = self.share()
        with self.assertRaises(NotFound):
            self.op("revoke", {"id": made["share"]["id"]}, place=self.other)

    def test_the_token_is_shown_once_and_only_its_hash_is_kept(self):
        made = self.share()
        kept = str(Share.objects.values().get())
        self.assertNotIn(made["token"], kept)
        self.assertNotIn(made["token"], str(self.op("list", {"type": DOC, "id": self.doc})))
        self.assertNotIn(Share.objects.get().token_hash, str(self.op("list", {"type": DOC, "id": self.doc})))

    def test_the_place_says_where_links_open_and_how_long_they_last(self):
        self.assertEqual(self.share()["url"], "")
        self.setting("sharing.public_url", "https://app.example.com/shared")
        self.setting("sharing.most_days", 7)
        made = self.share()
        self.assertEqual(made["url"], f"https://app.example.com/shared#{made['token']}")
        with self.assertRaises(Invalid) as caught:
            self.share(ends_at=(timezone.now() + timedelta(days=9)).isoformat())
        self.assertEqual(caught.exception.fields, {"ends_at": "sharing_too_long"})

    def test_managers_see_and_take_back_every_link_into_the_place(self):
        mine, theirs = self.share(note="One"), self.share(ITEM, self.ids["Pay"], note="Two")
        found = self.op("place.list")["items"]
        self.assertEqual([(x["note"], x["thing"]["title"]) for x in found], [("One", "Handbook"), ("Two", "Pay")])
        with self.assertRaises(Forbidden):
            self.op("place.list", token=self.writer_token)
        self.op("place.revoke", {"id": theirs["share"]["id"]})
        self.assertEqual([x["note"] for x in self.op("place.list", {"status": "live"})["items"]], ["One"])
        self.assertEqual([x["note"] for x in self.op("mine", {"status": "revoked"})["items"]], ["Two"])
        self.later(days=1)
        self.assertEqual([x["id"] for x in self.op("place.list", {"status": "ended"})["items"]],
                         [mine["share"]["id"]])
        page = self.op("place.list", {"limit": 1})
        self.assertEqual(len(self.op("place.list", {"limit": 1, "cursor": page["next"]})["items"]), 1)

    def test_whoever_made_a_link_may_take_it_back_later(self):
        self.grants.grant(self.writer, "versions.manage", self.place)
        made = self.share(token=self.writer_token)
        self.grants.grants.clear()
        self.grants.grant(self.writer, USE, self.place)
        with self.assertRaises(NotFound):
            self.op("change", {"id": made["share"]["id"], "note": "x"}, self.writer_token)
        self.assertEqual(self.op("revoke", {"id": made["share"]["id"]}, self.writer_token)["status"], "revoked")

    def test_one_thing_has_at_most_so_many_working_links(self):
        now = timezone.now()
        Share.objects.bulk_create([Share(id=new_id(), container_id=self.place.id, subject_type=DOC, subject_id=self.doc,
                                         token_hash=f"{n:064}", ends_at=now + timedelta(days=1), created_at=now)
                                   for n in range(e.MAX_LIVE)])
        with self.assertRaises(Conflict) as caught:
            self.share()
        self.assertEqual(caught.exception.code, "sharing_too_many")
        old = Share.objects.first()
        Share.objects.filter(id=old.id).update(ends_at=now - timedelta(days=1))
        self.share()
        with self.assertRaises(Conflict):  # an ended one takes a place again when it is given a later end
            self.op("change", {"id": str(old.id), "ends_at": (now + timedelta(days=1)).isoformat()})


class Owners(SharingTestCase):
    def test_removing_a_document_takes_its_links_and_its_items_links(self):
        self.share()
        self.share(ITEM, self.ids["Pay"])
        self.versions("repository.archive", {"id": self.doc, "archived": True})
        self.versions("repository.remove", {"id": self.doc})
        with self.captureOnCommitCallbacks(execute=True):
            while deliver():
                pass
        self.assertFalse(Share.objects.exists())

    def test_what_is_kept_about_a_person_can_be_read_and_forgotten(self):
        link = self.share()["token"]
        ctx = Context(actor=self.boss, container=self.place, request_id=new_id(), now=timezone.now())
        self.assertEqual([(x["made"], x["revoked"]) for x in personal.export(ctx, self.boss.id)], [(True, False)])
        self.assertEqual(personal.forget(ctx, self.boss.id), 1)
        self.assertEqual(personal.export(ctx, self.boss.id), [])
        self.held("open", link)

    def test_what_a_package_keeps_to_itself_is_not_shared(self):
        from siliconie.versions.infrastructure.documents import Document

        class Own(Document):
            managed = True

        link = self.share()["token"]
        with registry.use("versions.kind", Own()):
            with self.assertRaises(NotFound):
                self.share()
            self.refused("no_such_share_link", "open", link, NotFound)


class AtOnce(TransactionTestCase):
    def test_two_people_cannot_both_take_the_last_place(self):
        key = uuid4()
        place = ContainerRef(id=key, kind="organisation", path=(key,), boundary=key)

        @plugin("test_things")
        class Things(Subject):
            type = "test.thing"

            def place(self, ctx, thing_id):
                return key

            def can_share(self, ctx, thing_id):
                return True

        now = timezone.now()
        Share.objects.bulk_create([Share(id=new_id(), container_id=key, subject_type="test.thing", subject_id="1",
                                         token_hash=f"{n:064}", ends_at=now + timedelta(days=1), created_at=now)
                                   for n in range(e.MAX_LIVE - 1)])
        barrier, out = threading.Barrier(4), []

        def run():
            ctx = Context(actor=ActorRef(uuid4(), "person"), container=place, request_id=new_id(), now=timezone.now())
            try:
                barrier.wait(10)
                with transaction.atomic():
                    sharing.create(ctx, "test.thing", "1")
                out.append("made")
            except Conflict as exc:
                out.append(exc.code)
            except Exception as exc:
                out.append(repr(exc))
            finally:
                connection.close()

        with types.use("test", TypeSpec("test.thing"), implements={"test.thing": ["sharing.subject"]}), \
                registry.use("sharing.subject", Things()):
            threads = [threading.Thread(target=run) for _ in range(4)]
            for x in threads:
                x.start()
            for x in threads:
                x.join(30)
        self.assertEqual(sorted(out), ["made", *["sharing_too_many"] * 3])
