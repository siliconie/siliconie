import io
import tempfile
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

from django.test import override_settings

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, TypeSpec, Upload, plugin, registry, types
from siliconie.kernel.isolation import system_context
from siliconie.kernel.testing import LayerTests

from siliconie.engagement.application import personal
from siliconie.engagement.infrastructure.models import Counter, Reaction
from siliconie.engagement.interface import api as engagement
from siliconie.engagement.interface.targets import RATE, REACT, REPORT, RatingRules, ReactionRules, Rules, TargetType
from support import EngagementTestCase

NOTE = "test.note"


@plugin("test_notes")
class Notes(TargetType):
    """Notes kept in memory: each in a place, by an author, hidden from some people, with its own rules."""

    type = NOTE

    def __init__(self):
        self.notes = {}

    def add(self, place, author, *, hidden=(), rules=None, title="a note"):
        nid = str(uuid4())
        self.notes[nid] = {"place": place, "author": author.id, "hidden": {p.id for p in hidden}, "rules": rules,
                           "title": title}
        return nid

    def place(self, ctx, target_id):
        n = self.notes.get(target_id)
        return None if n is None else n["place"]

    def can_see(self, ctx, target_id):
        n = self.notes.get(target_id)
        return n is not None and ctx.actor.id not in n["hidden"]

    def rules(self, ctx, target_id):
        return self.notes[target_id]["rules"] or Rules()

    def can_moderate(self, ctx, target_id):
        return ctx.actor.id == self.notes[target_id]["author"]

    def about(self, ctx, target_id):
        n = self.notes[target_id]
        return {"title": n["title"], "link": f"/notes/{target_id}", "owner": n["author"]}


class Base(EngagementTestCase):
    def setUp(self):
        super().setUp()
        self.board = Notes()
        stack = ExitStack()
        stack.enter_context(registry.use("engagement.target", self.board))
        stack.enter_context(types.use("test", TypeSpec(NOTE), implements={NOTE: ["engagement.target"]}))
        self.addCleanup(stack.close)
        self.boss, self.boss_token, self.org = self.owner("Boss")
        self.asha, self.asha_token = self.person("Asha")
        self.juma, self.juma_token = self.person("Juma")
        self.place = self.org["id"]

    def note(self, author=None, **extra):
        return self.board.add(self.place, author or self.boss, **extra)

    def act(self, operation, data=None, token=None):
        return self.call(operation, data, token=token or self.asha_token)

    def react(self, nid, value="👍", token=None, kind="emoji"):
        return self.act("engagement.react", {"target_type": NOTE, "target_id": nid, "value": value, "kind": kind},
                        token)

    def inbox(self, token):
        return [n["title"] for n in self.call("notifications.inbox.list", token=token)["items"]]


class Layers(LayerTests):
    package = "siliconie.engagement"


class Reactions(Base):
    def test_pressing_adds_removes_and_switches_a_reaction(self):
        nid = self.note()
        out = self.react(nid)
        self.assertEqual((out["action"], out["counts"], out["mine"]), ("added", {"emoji:👍": 1}, ["emoji:👍"]))
        out = self.react(nid, "❤️")
        self.assertEqual((out["action"], out["counts"], out["mine"]),
                         ("changed", {"emoji:❤️": 1}, ["emoji:❤️"]))
        self.react(nid, "❤️", self.juma_token)
        out = self.react(nid, "❤️")
        self.assertEqual((out["action"], out["counts"], out["total"], out["mine"]),
                         ("removed", {"emoji:❤️": 1}, 1, []))

    def test_a_target_allows_several_and_only_some_emoji(self):
        nid = self.note(rules=Rules(reactions=ReactionRules(max_per_person=2, emojis=frozenset({"👍", "🎉"}))))
        self.react(nid)
        self.react(nid, "🎉")
        with self.assertRaises(Conflict) as refused:
            self.react(nid, "❤️")
        self.assertEqual(refused.exception.code, "reaction_not_available")
        fixed = self.note(rules=Rules(reactions=ReactionRules(allow_change=False, allow_remove=False)))
        self.react(fixed)
        for value in ("👍", "🎉"):
            with self.assertRaises(Conflict) as refused:
                self.react(fixed, value)
            self.assertEqual(refused.exception.code, "reaction_final")

    def test_nobody_engages_with_what_they_may_not_see(self):
        nid = self.note(hidden=[self.asha])
        with self.assertRaises(NotFound) as refused:
            self.react(nid)
        self.assertEqual(refused.exception.code, "target_not_found")
        with self.assertRaises(NotFound) as refused:
            self.act("engagement.react", {"target_type": "other.thing", "target_id": "1", "value": "👍"})
        self.assertEqual(refused.exception.code, "target_type_unknown")
        with self.assertRaises(NotFound):
            self.react(str(uuid4()))
        off = self.note(rules=Rules(actions=frozenset({REPORT})))
        with self.assertRaises(Conflict) as refused:
            self.react(off)
        self.assertEqual(refused.exception.code, "react_not_allowed")

    def test_the_owner_is_told_of_reactions_but_not_of_their_own_or_a_switch(self):
        nid = self.note()
        self.react(nid)
        self.react(nid, "❤️")
        self.react(nid, token=self.boss_token)
        self.assertEqual(self.inbox(self.boss_token).count("New reaction"), 1)

    def test_who_reacted(self):
        nid = self.note()
        self.react(nid)
        self.react(nid, "🎉", self.juma_token)
        rows = self.act("engagement.reactions", {"target_type": NOTE, "target_id": nid})["items"]
        self.assertEqual([(r["person"]["name"], r["value"]) for r in rows], [("Juma", "🎉"), ("Asha", "👍")])
        rows = self.act("engagement.reactions", {"target_type": NOTE, "target_id": nid, "key": "emoji:👍"})["items"]
        self.assertEqual([r["person"]["name"] for r in rows], ["Asha"])


class Ratings(Base):
    def test_ratings_are_off_unless_the_owner_allows_them(self):
        with self.assertRaises(Conflict) as refused:
            self.act("engagement.rate", {"target_type": NOTE, "target_id": self.note(), "value": 4})
        self.assertEqual(refused.exception.code, "rate_not_allowed")

    def test_one_rating_each_with_an_average_and_a_spread(self):
        nid = self.note(rules=Rules(actions=frozenset({RATE, REACT})))
        self.act("engagement.rate", {"target_type": NOTE, "target_id": nid, "value": 2})
        self.act("engagement.rate", {"target_type": NOTE, "target_id": nid, "value": 5, "review": "Lovely"})
        self.act("engagement.rate", {"target_type": NOTE, "target_id": nid, "value": 4}, self.juma_token)
        with self.assertRaises(Invalid):
            self.act("engagement.rate", {"target_type": NOTE, "target_id": nid, "value": 6})
        summary = self.act("engagement.summary", {"target_type": NOTE, "target_id": nid})
        self.assertEqual((summary["rating"]["count"], summary["rating"]["average"], summary["mine"]["rating"]),
                         (2, 4.5, 5))
        self.assertEqual(summary["rating"]["spread"], {"1": 0, "2": 0, "3": 0, "4": 1, "5": 1})
        reviews = self.act("engagement.reviews", {"target_type": NOTE, "target_id": nid})["items"]
        self.assertEqual([(r["person"]["name"], r["review"]) for r in reviews], [("Asha", "Lovely")])
        self.act("engagement.unrate", {"target_type": NOTE, "target_id": nid})
        summary = self.act("engagement.summary", {"target_type": NOTE, "target_id": nid}, self.juma_token)
        self.assertEqual((summary["rating"]["count"], summary["rating"]["average"]), (1, 4.0))
        self.assertEqual(self.inbox(self.boss_token).count("New rating"), 2)  # changing a rating tells nobody


class RatingReplies(Base):
    def rate(self, nid, value, token=None, **more):
        return self.act("engagement.rate", {"target_type": NOTE, "target_id": nid, "value": value, **more}, token)

    def test_criteria_replies_and_hiding(self):
        nid = self.note(rules=Rules(actions=frozenset({RATE}), ratings=RatingRules(criteria=("taste", "service"))))
        mine = self.rate(nid, 5, review="Great tea", criteria={"taste": 5, "service": 3})
        self.rate(nid, 1, self.juma_token, review="Spam spam", criteria={"taste": 1})
        with self.assertRaises(Invalid):
            self.rate(nid, 4, criteria={"price": 2})
        summary = self.act("engagement.summary", {"target_type": NOTE, "target_id": nid})
        self.assertEqual((summary["rating"]["count"], summary["rating"]["criteria"]),
                         (2, {"taste": 3.0, "service": 3.0}))

        with self.assertRaises(Forbidden):  # only the note's moderators (its author)
            self.act("engagement.rating.reply", {"id": str(mine["id"]), "reply": "Thanks"}, self.juma_token)
        self.act("engagement.rating.reply", {"id": str(mine["id"]), "reply": "Thank you!"}, self.boss_token)
        self.assertIn("Your rating got a reply", self.inbox(self.asha_token))

        juma = next(r for r in self.act("engagement.reviews", {"target_type": NOTE, "target_id": nid})["items"]
                    if r["review"] == "Spam spam")
        with self.assertRaises(Invalid):
            self.act("engagement.rating.hide", {"id": str(juma["id"]), "reason": "no"}, self.boss_token)
        self.act("engagement.rating.hide", {"id": str(juma["id"]), "reason": "Not about the tea"}, self.boss_token)
        summary = self.act("engagement.summary", {"target_type": NOTE, "target_id": nid})
        self.assertEqual((summary["rating"]["count"], summary["rating"]["average"], summary["rating"]["criteria"]),
                         (1, 5.0, {"taste": 5.0, "service": 3.0}))
        seen = self.act("engagement.reviews", {"target_type": NOTE, "target_id": nid})["items"]
        self.assertEqual([(r["review"], r["reply"]) for r in seen], [("Great tea", "Thank you!")])
        everything = self.act("engagement.reviews", {"target_type": NOTE, "target_id": nid}, self.boss_token)["items"]
        self.assertEqual(sorted(r["hidden"] for r in everything), [False, True])

        self.rate(nid, 2, self.juma_token)  # rating again keeps it hidden and uncounted
        self.assertEqual(self.act("engagement.summary", {"target_type": NOTE, "target_id": nid})["rating"]["count"],
                         1)
        self.act("engagement.rating.hide", {"id": str(juma["id"]), "hidden": False}, self.boss_token)
        self.assertEqual(self.act("engagement.summary", {"target_type": NOTE, "target_id": nid})["rating"]["count"],
                         2)
        self.act("engagement.unrate", {"target_type": NOTE, "target_id": nid}, self.juma_token)
        self.assertEqual(self.act("engagement.summary", {"target_type": NOTE, "target_id": nid})["rating"]["count"],
                         1)


class Keeping(Base):
    def test_bookmarks_in_collections_and_follows(self):
        a, b = self.note(), self.note()
        self.act("engagement.bookmark", {"target_type": NOTE, "target_id": a, "collection": "Recipes"})
        self.act("engagement.bookmark", {"target_type": NOTE, "target_id": b})
        self.act("engagement.bookmark", {"target_type": NOTE, "target_id": b, "collection": "Recipes"})  # moved
        self.assertEqual(self.act("engagement.collections")["items"], [{"name": "Recipes", "count": 2}])
        kept = self.act("engagement.mine", {"kind": "bookmarks", "collection": "Recipes"})["items"]
        self.assertEqual([k["target_id"] for k in kept], [b, a])
        self.act("engagement.follow", {"target_type": NOTE, "target_id": a})
        self.act("engagement.follow", {"target_type": NOTE, "target_id": a}, self.juma_token)
        self.assertEqual(set(engagement.followers(NOTE, a)), {self.asha.id, self.juma.id})
        self.board.notes[a]["hidden"].add(self.asha.id)  # what you can no longer see drops out of your lists
        kept = self.act("engagement.mine", {"kind": "bookmarks"})["items"]
        self.assertEqual([k["target_id"] for k in kept], [b])
        self.act("engagement.unbookmark", {"target_type": NOTE, "target_id": a})  # but can still be let go
        self.act("engagement.unfollow", {"target_type": NOTE, "target_id": a})
        self.assertEqual(engagement.followers(NOTE, a), [self.juma.id])
        counter = Counter.objects.get(target_type=NOTE, target_id=a)
        self.assertEqual((counter.bookmarks, counter.follows), (0, 1))

    def test_sharing_to_another_target_or_outside(self):
        nid, there = self.note(), self.note(author=self.juma)
        out = self.act("engagement.share", {"target_type": NOTE, "target_id": nid, "destination_type": NOTE,
                                            "destination_id": there, "note": "Look"})
        self.assertEqual((out["destination_id"], out["note"]), (there, "Look"))
        self.act("engagement.share", {"target_type": NOTE, "target_id": nid})
        hidden = self.note(hidden=[self.asha])
        with self.assertRaises(Invalid):
            self.act("engagement.share", {"target_type": NOTE, "target_id": nid, "destination_type": NOTE,
                                          "destination_id": hidden})
        state = self.act("engagement.state", {"target_type": NOTE, "targets": [nid]})["targets"][nid]
        self.assertEqual(state["counts"]["shares"], 2)
        self.assertEqual(self.inbox(self.boss_token).count("Shared"), 2)


class Reports(Base):
    def report(self, nid, token=None, reason="spam"):
        return self.act("engagement.report", {"target_type": NOTE, "target_id": nid, "reason": reason}, token)

    def test_a_report_is_decided_by_the_targets_moderators_and_closed_stays_closed(self):
        nid = self.note()
        filed = self.report(nid)
        with self.assertRaises(Conflict) as refused:
            self.report(nid)
        self.assertEqual(refused.exception.code, "already_reported")
        with self.assertRaises(Invalid):
            self.report(nid, self.juma_token, reason="other")  # other needs details
        summary = self.act("engagement.summary", {"target_type": NOTE, "target_id": nid}, self.boss_token)
        self.assertEqual((summary["can"]["moderate"], summary["reports_open"]), (True, 1))
        with self.assertRaises(Forbidden):
            self.act("engagement.report.of_target", {"target_type": NOTE, "target_id": nid}, self.juma_token)
        with self.assertRaises(NotFound):
            self.act("engagement.report.decide", {"id": filed["id"], "status": "dismissed"}, self.juma_token)
        rows = self.act("engagement.report.of_target", {"target_type": NOTE, "target_id": nid},
                        self.boss_token)["items"]
        self.assertEqual([r["reporter"]["name"] for r in rows], ["Asha"])
        self.act("engagement.report.decide", {"id": filed["id"], "status": "resolved", "note": "Removed"},
                 self.boss_token)
        with self.assertRaises(Conflict) as refused:
            self.act("engagement.report.decide", {"id": filed["id"], "status": "dismissed"}, self.boss_token)
        self.assertEqual(refused.exception.code, "report_closed")
        mine = self.act("engagement.report.mine")["items"]
        self.assertEqual((mine[0]["status"], mine[0]["note"]), ("resolved", "Removed"))
        self.assertIn("Your report", self.inbox(self.asha_token))
        told = self.call("notifications.inbox.list", token=self.asha_token)["items"]
        self.assertTrue(any(n["body"].endswith("\n\nRemoved") for n in told))  # the moderator's note reaches them
        self.report(nid)  # once closed, it may be reported again
        place = {"place": str(self.place)}
        rows = self.act("engagement.report.to_decide", place, self.boss_token)["items"]
        self.assertEqual(([r["status"] for r in rows], rows[0]["about"]["title"]), (["open"], "a note"))
        self.assertEqual(self.act("engagement.report.to_decide", place, self.juma_token)["items"], [])
        done = self.act("engagement.report.to_decide", {**place, "status": "resolved"}, self.boss_token)["items"]
        self.assertEqual([r["note"] for r in done], ["Removed"])
        self.assertEqual(Counter.objects.get(target_type=NOTE, target_id=nid).reports_open, 1)

    def test_platform_moderators_see_and_decide_every_report(self):
        filed = self.report(self.note(author=self.juma))
        mod, mod_token = self.person("Mod")
        self.grant_command(mod, "moderator")
        rows = self.call("engagement.report.list", token=mod_token, audience="platform")["items"]
        self.assertEqual([r["id"] for r in rows], [filed["id"]])
        out = self.act("engagement.report.decide", {"id": filed["id"], "status": "under_review"}, mod_token)
        self.assertEqual(out["status"], "under_review")
        with self.assertRaises(Forbidden):
            self.call("engagement.report.list", token=self.asha_token, audience="platform")


class Mentions(Base):
    def test_a_targets_package_sets_who_is_mentioned_and_only_new_people_are_told(self):
        nid = self.note(author=self.asha)
        ctx = self.ctx(self.asha, self.root)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(engagement.mention(ctx, NOTE, nid, [self.juma.id, self.asha.id]), [self.juma.id])
            engagement.mention(ctx, NOTE, nid, [self.juma.id, self.boss.id])
        self.settle()
        self.assertEqual(self.inbox(self.juma_token).count("You were mentioned"), 1)
        self.assertEqual(self.inbox(self.boss_token).count("You were mentioned"), 1)
        rows = self.act("engagement.mine", {"kind": "mentions"}, self.juma_token)["items"]
        self.assertEqual([(r["target_id"], r["by"]["name"]) for r in rows], [(nid, "Asha")])
        with self.captureOnCommitCallbacks(execute=True):
            engagement.mention(ctx, NOTE, nid, [self.boss.id])
        self.assertEqual(self.act("engagement.mine", {"kind": "mentions"}, self.juma_token)["items"], [])


class State(Base):
    def test_a_page_of_targets_at_once_leaving_out_what_you_may_not_see(self):
        a, b, hidden = self.note(), self.note(rules=Rules(actions=frozenset({RATE, REACT}))), self.note(
            hidden=[self.asha])
        self.react(a)
        self.react(a, "🎉", self.juma_token)
        self.act("engagement.follow", {"target_type": NOTE, "target_id": a})
        out = self.act("engagement.state", {"target_type": NOTE, "targets": [a, b, hidden]})["targets"]
        self.assertEqual(set(out), {a, b})
        self.assertEqual((out[a]["counts"]["reactions_total"], out[a]["mine"]["reactions"], out[a]["mine"]["follow"]),
                         (2, ["emoji:👍"], True))
        self.assertNotIn("rating", out[a])
        self.assertEqual((out[b]["rating"]["count"], sorted(out[b]["can"]["actions"])), (0, ["rate", "react"]))
        only = self.act("engagement.state", {"target_type": NOTE, "targets": [a], "parts": ["counts"]})["targets"]
        self.assertEqual(set(only[a]), {"counts"})
        with self.assertRaises(Invalid):
            self.act("engagement.state", {"target_type": NOTE, "targets": [str(i) for i in range(101)]})

    def test_the_most_engaged(self):
        a, b = self.note(), self.note()
        self.react(a)
        self.react(b)
        self.react(b, token=self.juma_token)
        top = self.act("engagement.top", {"target_type": NOTE})["items"]
        self.assertEqual([t["target_id"] for t in top], [b, a])


class Stickers(Base):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(SILICONIE_LOCAL_DISK={"root": Path(folder.name)})
        settings.enable()
        self.addCleanup(settings.disable)

    def manage(self, operation, data=None):
        return self.call(operation, data, token=self.boss_token, container=self.place, audience="manage")

    def sticker(self, pack):
        from siliconie.storage.infrastructure.bridge import Links

        started = self.manage("engagement.sticker.upload", {"pack": pack["id"], "name": "wave.png",
                                                            "content_type": "image/png", "size": 4})
        token = started["upload"]["url"].rsplit("/", 1)[-1]
        Links().receive(Upload("storage", token, io.BytesIO(b"\x89PNG"), 4, "image/png"))
        from siliconie.storage.interface import api as storage

        with system_context(self.place) as ctx:
            storage.finish(ctx, started["file"]["id"])
        return self.manage("engagement.sticker.add", {"pack": pack["id"], "file": started["file"]["id"],
                                                      "name": "Wave", "emoji": "👋"})

    def test_a_places_stickers_are_used_in_it_and_not_elsewhere(self):
        pack = self.manage("engagement.pack.create", {"code": "hello", "name": "Hello"})
        with self.assertRaises(Conflict):
            self.manage("engagement.pack.create", {"code": "hello", "name": "Again"})
        with self.assertRaises(Invalid):
            self.manage("engagement.sticker.upload", {"pack": pack["id"], "name": "a.pdf",
                                                      "content_type": "application/pdf", "size": 4})
        wave = self.sticker(pack)
        self.assertTrue(wave["url"])
        here = self.act("engagement.stickers", {"place": self.place})["packs"]
        self.assertEqual([(p["code"], [s["name"] for s in p["stickers"]]) for p in here], [("hello", ["Wave"])])
        self.assertEqual(self.act("engagement.stickers")["packs"], [])  # only the platform's
        out = self.react(self.note(), wave["id"], kind="sticker")
        self.assertEqual(out["mine"], [f"sticker:{wave['id']}"])
        _, other_token, other = self.owner("Other")
        elsewhere = self.board.add(other["id"], self.boss)
        with self.assertRaises(NotFound) as refused:
            self.react(elsewhere, wave["id"], kind="sticker")
        self.assertEqual(refused.exception.code, "sticker_not_found")
        self.manage("engagement.pack.update", {"id": pack["id"], "status": "archived"})
        with self.assertRaises(NotFound):
            self.react(self.note(), wave["id"], kind="sticker")
        no_stickers = self.note(rules=Rules(reactions=ReactionRules(stickers=False)))
        with self.assertRaises(Conflict):
            self.react(no_stickers, wave["id"], kind="sticker")


class PersonalData(Base):
    def test_a_person_s_engagement_is_exported_and_erased_out_of_every_count(self):
        nid = self.note(rules=Rules(actions=frozenset({RATE, REACT, REPORT})))
        self.react(nid)
        self.react(nid, token=self.juma_token)
        self.act("engagement.rate", {"target_type": NOTE, "target_id": nid, "value": 3})
        self.act("engagement.report", {"target_type": NOTE, "target_id": nid, "reason": "spam"})
        with system_context(self.root.id) as ctx:
            data = personal.export(ctx, self.asha.id)
            self.assertEqual((len(data["reactions"]), data["ratings"][0]["value"], len(data["reports"])), (1, 3, 1))
            self.assertEqual(personal.erase(ctx, self.asha.id), 3)
        c = Counter.objects.get(target_type=NOTE, target_id=nid)
        self.assertEqual((c.reactions, c.ratings_count, c.ratings_sum, c.reports_open), ({"emoji:👍": 1}, 0, 0, 0))

    def test_a_target_that_is_gone_is_forgotten(self):
        nid = self.note()
        self.react(nid)
        self.act("engagement.follow", {"target_type": NOTE, "target_id": nid})
        self.assertEqual(engagement.forget(NOTE, nid), 3)  # a reaction, a follow and the counter
        self.assertFalse(Reaction.objects.filter(target_id=nid).exists())
