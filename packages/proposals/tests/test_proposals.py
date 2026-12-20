import threading
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from django.db import connection, transaction
from django.test import SimpleTestCase, TransactionTestCase

from siliconie.kernel import ActorRef, Conflict, Forbidden, Invalid, NotFound, TypeSpec, registry, types
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import AttackTests, LayerTests

from siliconie.notifications.models import Notification
from siliconie.proposals.application import personal
from siliconie.proposals.domain import entities as e
from siliconie.proposals.domain import rules
from siliconie.proposals.interface import api as proposals
from siliconie.proposals.models import Credit, Proposal
from siliconie.versions.infrastructure.documents import Document
from siliconie.versions.interface import api as versions
from siliconie.versions.interface.api import ItemType, Kind
from support import ProposalsTestCase


class Course(Kind):
    type = "test.course"
    label = "Course"
    managed = True
    items = (ItemType("unit", under=("",)),)


class Layers(LayerTests):
    package = "siliconie.proposals"


class Attacks(AttackTests):
    packages = ["proposals"]


class Rules(SimpleTestCase):
    def test_a_review_stands_while_the_work_is_as_it_was(self):
        at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        one, two, ann, ben = (uuid4() for _ in range(4))
        p = e.Proposal(uuid4(), uuid4(), uuid4(), "x", 1, "T", uuid4(), uuid4(), sent_at=at + timedelta(hours=2))

        def said(person, verdict, head, hours):
            return e.Review(uuid4(), p.id, verdict, head, person_id=person, created_at=at + timedelta(hours=hours))

        early, good, late = said(ann, "changes", one, 1), said(ben, "good", one, 1), said(ann, "changes", one, 3)
        self.assertEqual(rules.standing(p, [early, good], one), [good])  # sending again answers what was asked
        self.assertEqual(rules.standing(p, [early, good, late], one), [late, good])
        self.assertEqual(rules.standing(p, [early, good, late], two), [])
        self.assertEqual(rules.standing(p, [good, said(ben, "changes", one, 3)], one)[0].verdict, "changes")

    def test_credit_is_given_once_for_each_part(self):
        a, b = uuid4(), uuid4()
        self.assertEqual(rules.credits([a, a], [b, b], b), [(a, "author"), (b, "reviewer"), (b, "acceptor")])


class Case(ProposalsTestCase):
    def setUp(self):
        super().setUp()
        stack = ExitStack()
        stack.enter_context(types.use("test", TypeSpec("test.course", extends="versions.repository")))
        stack.enter_context(registry.use("versions.kind", Course(), Document()))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.place = self.owner("Boss")
        for code, held in (("helper", ["versions.read", "proposals.read", "proposals.propose"]),
                           ("checker", ["versions.read", "proposals.read", "proposals.review"])):
            self.call("authority.role.create", {"code": code, "label": code, "audience": "manage",
                                                "permissions": held},
                      token=self.boss_token, container=self.place["id"], audience="manage")
        self.ann, self.ann_token = self.staff("Ann", "helper")
        self.cat, self.cat_token = self.staff("Cat", "checker")
        self.repo = str(self.op("versions.repository.create", {"title": "Handbook"})["id"])
        made = self.op("versions.save", {"repository": self.repo, "seen": None, "changes": [
            {"op": "add", "type": "section", "title": x, "body": f"{x}1\n{x}2", "ref": x} for x in "ABC"]})
        self.ids = {k: str(v) for k, v in made["added"].items()}

    def staff(self, name, role, place=None):
        p, token = self.person(name)
        self.join(p, place or self.place)
        self.grant_command(p, role, (place or self.place)["id"])
        return p, token

    def op(self, operation, data=None, token=None, place=None):
        return self.call(operation, data, token=token or self.boss_token, container=(place or self.place)["id"],
                         audience="manage")

    def mine(self, operation, p=None, **data):
        return self.op(f"proposals.{operation}", {**({"id": p["id"]} if p else {}), **data}, self.ann_token)

    def boss_(self, operation, p=None, **data):
        return self.op(f"proposals.{operation}", {**({"id": p["id"]} if p else {}), **data})

    def refused(self, code, fn, *args, error=Conflict, **more):
        with self.assertRaises(error) as caught:
            fn(*args, **more)
        self.assertEqual(caught.exception.code, code)

    def wrong(self, fields, fn, *args, **more):
        with self.assertRaises(Invalid) as caught:
            fn(*args, **more)
        self.assertEqual(caught.exception.fields, fields)

    def save(self, p, *changes, **more):
        return self.mine("save", p, changes=list(changes), seen=self.head(p), **more)

    def edit(self, p, item, **new):
        return self.save(p, {"op": "update", "item": self.ids[item], **new})

    def edit_main(self, item, **new):
        main = self.op("versions.tree", {"repository": self.repo})["revision"]["id"]
        return self.op("versions.save", {"repository": self.repo, "seen": main, "changes": [
            {"op": "update", "item": self.ids[item], **new}]})

    def head(self, p):
        return self.boss_("show", p)["source"]["head"]

    def heads(self, p):
        shown = self.boss_("show", p)
        return {"source_seen": shown["source"]["head"], "target_seen": shown["target"]["head"]}

    def titles(self):
        return [x["title"] for x in self.op("versions.tree", {"repository": self.repo})["items"]]

    def sent(self, title="Better", **titles):
        """Ann's proposal, with new titles for some items, sent."""
        p = self.mine("create", repository=self.repo, title=title)
        for item, new in (titles or {"A": "Apple"}).items():
            self.edit(p, item, title=new)
        return self.mine("send", p)

    def accept(self, p, **more):
        return self.boss_("accept", p, **{**self.heads(p), **more})

    def notices(self, person):
        return [(n.type, n.title) for n in Notification.objects.filter(recipient_id=person.id).order_by("id")
                if n.type.startswith("proposals.")]


class Proposing(Case):
    def test_from_a_suggestion_to_the_main_branch(self):
        p = self.mine("create", repository=self.repo, title="Better", description="Easier to read")
        self.assertEqual((p["number"], p["status"], p["source"]["name"], p["target"]["name"]),
                         (1, "draft", "proposal-1", "main"))
        self.refused("merging_nothing_new", self.mine, "send", p)
        self.edit(p, "A", title="Apple")
        self.assertEqual(self.notices(self.boss), [])
        p = self.mine("send", p)
        self.assertEqual((p["status"], p["changed_since"], p["signoff"]), ("open", False, None))
        self.assertEqual(self.notices(self.boss), [("proposals.sent", "New proposal: #1 Better")])
        self.assertEqual((self.notices(self.ann), self.notices(self.cat)), ([], []))
        self.refused("proposals_already_sent", self.mine, "send", p)
        self.op("proposals.review", {"id": p["id"], "verdict": "good", "seen": self.head(p)}, self.cat_token)
        found = self.boss_("preview", p)
        self.assertEqual([x["title"] for x in found["items"]], ["Apple"])
        self.assertEqual(self.boss_("item.show", p, item=self.ids["A"])["item"]["title"], "Apple")
        done = self.accept(p)
        self.assertEqual((done["revision"]["how"], done["revision"]["message"]), ("merge", "#1 Better"))
        self.assertEqual((done["proposal"]["status"], done["proposal"]["source"]["status"],
                          done["proposal"]["taken"][0]["whole"]), ("accepted", "closed", True))
        self.assertEqual(self.titles(), ["Apple", "B", "C"])
        self.assertEqual(self.notices(self.ann), [("proposals.accepted", "Accepted: #1 Better")])
        credits = self.boss_("credit.list", repository=self.repo, revision=done["revision"]["id"])["items"]
        self.assertEqual({(x["person"], x["role"]) for x in credits},
                         {(str(self.ann.id), "author"), (str(self.cat.id), "reviewer"),
                          (str(self.boss.id), "acceptor")})
        self.refused("proposals_finished", self.accept, p)
        self.refused("proposals_finished", self.edit, p, "B", title="Late")

    def test_changes_are_asked_for_and_made(self):
        p = self.sent()
        look = {"id": p["id"], "verdict": "changes", "seen": self.head(p)}
        self.wrong({"note": "required"}, self.op, "proposals.review", look, self.cat_token)
        back = self.op("proposals.review", {**look, "note": "Say why"}, self.cat_token)
        self.assertEqual((back["status"], back["reviews"][0]["stands"]), ("returned", True))
        self.assertEqual(Notification.objects.get(type="proposals.returned").body, "Say why")
        self.refused("proposals_returned", self.accept, p)
        self.edit(p, "A", body="Because")
        again = self.mine("send", p)
        self.assertEqual((again["status"], again["reviews"][0]["stands"]), ("open", False))
        self.accept(p)
        credits = Credit.objects.filter(role="reviewer").count()
        self.assertEqual(credits, 0)  # what was asked for is not a yes to what came

    def test_work_that_changed_is_looked_at_again(self):
        p = self.sent()
        seen = self.heads(p)
        self.edit(p, "B", title="Bee")
        self.assertTrue(self.boss_("show", p)["changed_since"])
        self.refused("merging_moved_on", self.accept, p, **seen)
        self.refused("proposals_moved_on", self.boss_, "review", p, verdict="good", seen=seen["source_seen"])
        self.accept(p)
        self.assertEqual(self.titles(), ["Apple", "Bee", "C"])

    def test_a_part_is_taken_and_the_rest_waits(self):
        p = self.sent(A="Apple", B="Bee", C="Sea")
        done = self.accept(p, items=[self.ids["A"]], note="The rest later")
        self.assertEqual((done["proposal"]["status"], done["proposal"]["source"]["status"], self.titles()),
                         ("open", "open", ["Apple", "B", "C"]))
        self.assertEqual(self.notices(self.ann)[-1], ("proposals.partly", "Accepted in part: #1 Better"))
        self.assertEqual({x["title"] for x in self.boss_("preview", p)["items"]}, {"Bee", "Sea"})
        self.wrong({"note": "required"}, self.accept, p, items=[self.ids["B"]], finish=True)
        self.assertEqual(self.titles(), ["Apple", "B", "C"])  # nothing was kept of it
        done = self.accept(p, items=[self.ids["B"]], finish=True, note="C is right as it is")
        self.assertEqual((done["proposal"]["status"], [x["whole"] for x in done["proposal"]["taken"]], self.titles()),
                         ("accepted", [False, False], ["Apple", "Bee", "C"]))

    def test_the_author_settles_what_both_changed(self):
        p = self.sent()
        self.edit_main("A", title="Main")
        self.refused("merging_unsettled", self.accept, p)
        found = self.mine("behind", p)
        self.assertEqual((found["open"], found["target"]["id"]), (1, p["source"]["id"]))
        settled = [{"item": self.ids["A"], "part": "title", "take": "value", "value": "Both"}]
        self.mine("catch_up", p, settled=settled, source_seen=found["source"]["head"],
                  target_seen=found["target"]["head"])
        self.assertEqual(self.boss_("preview", p)["open"], 0)
        self.accept(p)
        self.assertEqual(self.titles()[0], "Both")

    def test_everybody_who_worked_on_it_is_credited_and_none_of_them_reviews(self):
        p = self.sent()
        self.op("versions.save", {"repository": self.repo, "branch": p["source"]["id"], "seen": self.head(p),
                                  "changes": [{"op": "update", "item": self.ids["B"], "title": "Bee"}]})
        self.refused("proposals_own_work", self.boss_, "review", p, verdict="good", seen=self.head(p))
        done = self.accept(p)
        credits = self.boss_("credit.list", repository=self.repo)["items"]
        self.assertEqual({(x["person"], x["role"]) for x in credits},
                         {(str(self.ann.id), "author"), (str(self.boss.id), "author"),
                          (str(self.boss.id), "acceptor")})
        self.assertEqual({x["revision"] for x in credits}, {done["revision"]["id"]})

    def test_work_from_another_repository(self):
        first = self.op("versions.tree", {"repository": self.repo})
        self.edit_main("C", title="Cherry")
        ann = self.ctx(self.ann, self.place["id"])
        p = proposals.create(ann, self.repo, "Better", at=first["revision"]["id"])
        nodes = [{"id": UUID(x["id"]), "parent": None, "content": UUID(x["content"])} for x in first["items"][:2]]
        boss = self.ctx(self.boss, self.place["id"])
        self.refused("proposals_not_yours", proposals.put, boss, p["id"], nodes)
        self.assertEqual(proposals.put(ann, p["id"], nodes[::-1], message="From a copy")["how"], "copy")
        shown = self.boss_("show", {"id": str(p["id"])})
        self.assertNotEqual(shown["source"]["head"], first["revision"]["id"])
        self.assertEqual(self.titles(), ["A", "B", "Cherry"])

    def test_refusing_withdrawing_and_replacing(self):
        one, two, three = self.sent("One"), self.sent("Two", B="Bee"), self.sent("Three", C="Sea")
        self.assertEqual([x["number"] for x in (one, two, three)], [1, 2, 3])
        self.wrong({"note": "required"}, self.boss_, "refuse", one, note=" ")
        shown = self.boss_("refuse", one, note="Apples are elsewhere")
        self.assertEqual((shown["status"], shown["note"]), ("refused", "Apples are elsewhere"))
        self.wrong({"by": "proposals_cannot_replace"}, self.boss_, "replace", two, by=one["id"])
        self.wrong({"by": "proposals_cannot_replace"}, self.boss_, "replace", two, by=two["id"])
        shown = self.boss_("replace", two, by=three["id"])
        self.assertEqual((shown["status"], shown["replaced_by"]), ("replaced", three["id"]))
        self.refused("proposals_not_yours", self.boss_, "withdraw", three)
        self.assertEqual(self.mine("withdraw", three)["status"], "withdrawn")
        self.assertEqual([t for t, _ in self.notices(self.ann)], ["proposals.refused", "proposals.replaced"])
        self.assertEqual(self.titles(), ["A", "B", "C"])
        self.assertEqual([b["name"] for b in self.op("versions.branch.list", {"repository": self.repo})["items"]],
                         ["main"])

    def test_a_branch_of_ones_own(self):
        side = self.op("versions.branch.create", {"repository": self.repo, "name": "side"})["id"]
        main = self.boss_("create", repository=self.repo, title="X")["target"]["id"]
        self.refused("proposals_not_your_branch", self.mine, "create", repository=self.repo, title="T", source=side)
        self.wrong({"source": "proposals_from_main"}, self.boss_, "create", repository=self.repo, title="T",
                   source=main, target=side)
        self.wrong({"source": "proposals_same_branch"}, self.boss_, "create", repository=self.repo, title="T",
                   source=main)
        p = self.boss_("create", repository=self.repo, title="T", source=side)
        self.refused("proposals_branch_taken", self.boss_, "create", repository=self.repo, title="T", source=side)
        self.boss_("withdraw", p)
        self.assertEqual(self.op("versions.branch.list", {"repository": self.repo})["items"][1]["status"], "open")
        self.assertEqual(self.boss_("create", repository=self.repo, title="T", source=side)["status"], "draft")

    def test_a_name_somebody_took_is_no_trouble(self):
        self.op("versions.branch.create", {"repository": self.repo, "name": "Proposal-1"})
        self.assertTrue(self.mine("create", repository=self.repo, title="T")["source"]["name"]
                        .startswith("proposal-1-"))


class Seeing(Case):
    def test_drafts_are_their_authors_and_those_who_decide(self):
        p = self.mine("create", repository=self.repo, title="Not yet")
        one = {"id": p["id"]}
        self.refused("no_such_proposal", self.op, "proposals.show", one, self.cat_token, error=NotFound)
        self.refused("no_such_proposal", self.op, "proposals.preview", one, self.cat_token, error=NotFound)
        self.assertEqual(self.op("proposals.list", {}, self.cat_token)["items"], [])
        for token in (self.ann_token, self.boss_token):
            self.assertEqual(len(self.op("proposals.list", {"repository": self.repo}, token)["items"]), 1)
        self.boss_("refuse", p, note="Left behind")  # nobody was told of it, so nobody hears
        self.assertEqual(self.notices(self.ann), [])

    def test_lists(self):
        made = [self.sent(f"T{n}", A=f"A{n}") for n in range(3)]
        self.boss_("refuse", made[0], note="No")
        page = self.op("proposals.list", {"limit": 1}, self.cat_token)
        self.assertEqual([x["number"] for x in page["items"]], [3])
        page = self.op("proposals.list", {"limit": 1, "cursor": page["next"]}, self.cat_token)
        self.assertEqual(([x["number"] for x in page["items"]], page["next"]), ([2], None))
        self.assertEqual([x["number"] for x in self.boss_("list", status="refused")["items"]], [1])
        self.assertEqual(len(self.boss_("list", status="")["items"]), 3)
        self.assertEqual(self.boss_("list", mine=True)["items"], [])
        self.wrong({"status": "unknown"}, self.boss_, "list", status="odd")

    def test_who_may(self):
        p = self.sent()
        heads = self.heads(p)
        for op, token, data in (("accept", self.ann_token, heads), ("accept", self.cat_token, heads),
                                ("refuse", self.cat_token, {"note": "No"}),
                                ("review", self.ann_token, {"verdict": "good", "seen": heads["source_seen"]}),
                                ("send", self.cat_token, {})):
            with self.assertRaises(Forbidden):
                self.op(f"proposals.{op}", {"id": p["id"], **data}, token)
        with self.assertRaises(Forbidden):  # she may propose, not save to the main branch
            self.op("versions.save", {"repository": self.repo, "seen": heads["target_seen"], "changes": []},
                    self.ann_token)
        self.refused("proposals_not_yours", self.boss_, "save", p, changes=[], seen=heads["source_seen"])
        self.refused("proposals_not_yours", self.boss_, "update", p, title="Mine")

    def test_a_protected_branch_takes_a_manager(self):
        self.call("authority.role.create", {"code": "taker", "label": "taker", "audience": "manage", "permissions": [
            "proposals.read", "proposals.accept"]}, token=self.boss_token, container=self.place["id"],
                  audience="manage")
        _, token = self.staff("Tom", "taker")
        p = self.sent()
        self.op("versions.branch.update", {"repository": self.repo, "id": p["target"]["id"], "protected": True})
        data = {"id": p["id"], **self.heads(p)}
        self.refused("versions_branch_protected", self.op, "proposals.accept", data, token)
        self.op("proposals.accept", data)

    def test_another_place_sees_nothing(self):
        p = self.sent()
        _, token, other = self.owner("Other")
        for op in ("show", "preview", "send", "withdraw"):
            self.refused("no_such_proposal", self.op, f"proposals.{op}", {"id": p["id"]}, token, other,
                         error=NotFound)
        with self.assertRaises(NotFound):
            self.op("proposals.create", {"repository": self.repo, "title": "T"}, token, other)
        self.assertEqual(self.op("proposals.list", {}, token, other)["items"], [])

    def test_a_managed_kind_is_its_packages_alone(self):
        ctx = self.ctx(self.ann, self.place["id"])
        with transaction.atomic():
            repo = versions.create(ctx, "test.course", "Bees")["id"]
            item = versions.save(ctx, repo, [{"op": "add", "type": "unit", "title": "Hive", "ref": "h"}])["added"]["h"]
            p = proposals.create(ctx, repo, "Better")
            seen = versions.branch(ctx, repo, p["source"])["head"]
            proposals.save(ctx, p["id"], [{"op": "update", "item": item, "title": "Hives"}], seen=seen)
            proposals.send(ctx, p["id"])
        self.settle()
        self.assertEqual(self.notices(self.boss), [])
        self.assertEqual(self.boss_("list")["items"], [])
        for op in ("show", "preview", "send"):
            with self.assertRaises(NotFound):
                self.boss_(op, p := {"id": str(p["id"])})
        boss = self.ctx(self.boss, self.place["id"])
        with transaction.atomic():
            shown = proposals.show(boss, p["id"])
            done = proposals.accept(boss, p["id"], source_seen=shown["source"]["head"],
                                    target_seen=shown["target"]["head"])
        self.assertEqual(done["proposal"]["status"], "accepted")
        self.assertEqual(len(proposals.of_repository(boss, repo, "test.course")), 1)
        self.assertEqual(len(proposals.credits(boss, repo, done["revision"]["id"])), 2)


class Together(Case):
    """With approvals and thread."""

    def flow(self):
        self.op("approvals.flow.set", {"subject_type": "proposals.proposal", "steps": [
            {"title": "Lead", "roles": ["manager"], "people": [], "needed": 1}]})
        self.ben, self.ben_token = self.staff("Ben", "manager")

    def answer(self, p, answer, note=""):
        waiting = self.op("approvals.request.waiting", {}, self.ben_token)["items"]
        (one,) = [x for x in waiting if x["subject_id"] == p["id"]]
        return self.op("approvals.request.decide", {"id": one["id"], "answer": answer, "note": note}, self.ben_token)

    def test_a_place_that_wants_a_sign_off(self):
        self.flow()
        p = self.sent()
        self.assertEqual(p["signoff"], "waiting")
        self.refused("proposals_not_signed_off", self.accept, p)
        self.edit(p, "B", title="Bee")  # what was asked is no longer what is there
        self.assertEqual(self.boss_("show", p)["signoff"], "needed")
        self.assertEqual(self.mine("send", p)["signoff"], "waiting")
        self.answer(p, "approve")
        self.assertEqual(self.boss_("show", p)["signoff"], "approved")
        self.accept(p, items=[self.ids["A"]])  # it stands for the rest too
        self.accept(p)
        credits = {(x.person_id, x.role) for x in Credit.objects.all()}
        self.assertIn((self.ben.id, "reviewer"), credits)

    def test_a_change_after_the_sign_off_needs_another(self):
        self.flow()
        p = self.sent()
        self.answer(p, "approve")
        self.edit(p, "B", title="Bee")
        self.refused("proposals_not_signed_off", self.accept, p)
        self.assertEqual(self.mine("send", p)["signoff"], "waiting")

    def test_a_no_sends_it_back(self):
        self.flow()
        p = self.sent()
        self.answer(p, "reject", "Not like this")
        shown = self.boss_("show", p)
        self.assertEqual((shown["status"], shown["reviews"][0]["note"], shown["reviews"][0]["person"]),
                         ("returned", "Not like this", str(self.ben.id)))
        told = Notification.objects.filter(recipient_id=self.ann.id, body="Not like this")
        self.assertEqual([n.type for n in told], ["approvals.rejected"])  # once, by approvals
        self.assertEqual(self.mine("send", p)["signoff"], "waiting")
        self.mine("withdraw", p)
        self.assertEqual(self.op("approvals.request.waiting", {}, self.ben_token)["items"], [])

    def test_a_flow_set_later_counts_too(self):
        p = self.sent()
        self.flow()
        self.refused("proposals_not_signed_off", self.accept, p)
        self.assertEqual(self.mine("send", p)["signoff"], "waiting")
        self.answer(p, "approve")
        self.accept(p)

    def test_talking_about_it(self):
        p = self.mine("create", repository=self.repo, title="Better")
        ask = {"subject_type": "proposals.proposal", "subject_id": p["id"]}

        def open_(token):
            return self.call("thread.subject.open", ask, token=token)

        with self.assertRaises(NotFound):  # not while it is a draft
            open_(self.ann_token)
        self.edit(p, "A", title="Apple")
        self.mine("send", p)
        thread = open_(self.cat_token)
        self.assertEqual((thread["title"], open_(self.ann_token)["id"]), ("#1 Better", thread["id"]))
        self.call("thread.message.send", {"id": thread["id"], "body": "Why?"}, token=self.cat_token)
        _, stranger = self.person("Zed")
        with self.assertRaises(NotFound):
            open_(stranger)


class Keeping(Case):
    def test_a_removed_repository_takes_its_proposals_along(self):
        self.accept(self.sent())
        self.op("versions.repository.archive", {"id": self.repo})
        with self.assertRaises(Conflict):
            self.mine("create", repository=self.repo, title="T")
        self.op("versions.repository.remove", {"id": self.repo})
        self.assertEqual((Proposal.objects.count(), Credit.objects.count()), (0, 0))

    def test_what_is_held_about_a_person(self):
        self.accept(self.sent())
        with system_context(UUID(self.place["id"])) as ctx:
            self.assertEqual(len(personal.export(ctx, self.ann.id)), 2)
            self.assertEqual(len(personal.export(ctx, self.boss.id)), 3)
            personal.forget(ctx, self.ann.id)
            personal.forget(ctx, self.boss.id)
            self.assertEqual(personal.export(ctx, self.ann.id) + personal.export(ctx, self.boss.id), [])
        self.assertEqual(Proposal.objects.get().title, "Better")


class AtOnce(TransactionTestCase):
    def test_numbers_and_a_branch_are_given_once(self):
        from siliconie.kernel import Context, ContainerRef, new_id
        from django.utils import timezone as clock

        key = uuid4()
        ctx = Context(actor=ActorRef(uuid4(), "person"), request_id=new_id(), now=clock.now(),
                      container=ContainerRef(id=key, kind="organisation", path=(key,), boundary=key))
        with transaction.atomic():
            repo = versions.create(ctx, "versions.document", "Handbook")["id"]
            versions.save(ctx, repo, [{"op": "add", "type": "section", "title": "A"}])
            side = versions.branch_start(ctx, repo, "side")["id"]
        barrier, out = threading.Barrier(6), []

        def run(n):
            try:
                barrier.wait(10)
                with transaction.atomic():
                    out.append(proposals.create(ctx, repo, "T", source=side if n % 2 else None)["number"])
            except Conflict as exc:
                out.append(exc.code)
            except Exception as exc:
                out.append(repr(exc))
            finally:
                connection.close()

        threads = [threading.Thread(target=run, args=(n,)) for n in range(6)]
        for x in threads:
            x.start()
        for x in threads:
            x.join(30)
        numbers = [x for x in out if isinstance(x, int)]
        self.assertEqual((sorted(numbers), [x for x in out if not isinstance(x, int)]),
                         ([1, 2, 3, 4], ["proposals_branch_taken"] * 2))
