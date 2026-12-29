from contextlib import ExitStack

from siliconie.kernel import Conflict, Forbidden, Invalid, NotFound, plugin, registry
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.templates.interface.kinds import Kind, Refused, Rejected

from support import TemplatesTestCase


class Layers(LayerTests):
    package = "siliconie.templates"


class Attacks(AttackTests):
    packages = ["templates"]


@plugin("checklists")
class Checklists(Kind):
    """A made-up kind of thing: a checklist, kept in memory."""

    key = "test.checklist"
    label = "Checklist"
    permission = "templates.use"

    def __init__(self):
        self.made = {}
        self.mine = {"lst-1": {"steps": ["Open the doors", "Count the chairs"]}}

    def check(self, payload):
        steps = payload.get("steps")
        if not isinstance(steps, list) or not steps:
            raise Rejected("payload", "no_steps")
        return {"steps": [str(s) for s in steps]}

    def capture(self, ctx, thing_id):
        if thing_id not in self.mine:
            raise Refused("unknown_template")
        return dict(self.mine[thing_id])

    def make(self, ctx, payload, name):
        key = f"made-{len(self.made) + 1}"
        self.made[key] = {"place": ctx.container.id, "name": name, **payload}
        return {"id": key, "label": name}


@plugin("locked")
class Locked(Checklists):
    key = "test.locked"
    label = "Locked"
    permission = "nobody.has.this"


class TemplateTests(TemplatesTestCase):
    def setUp(self):
        super().setUp()
        self.kind, self.locked = Checklists(), Locked()
        stack = ExitStack()
        stack.enter_context(registry.use("templates.kind", self.kind, self.locked))
        self.addCleanup(stack.close)
        self.ana, self.school = self.owner("Ana")
        self.ben, self.church = self.owner("Ben")

    def at(self, op, data=None, who=None, place=None, audience="manage"):
        return self.call(f"templates.{op}", data, who or self.ana, place or self.school, audience)

    def shared(self, visibility="everyone"):
        t = self.at("template.create", {"kind": "test.checklist", "name": "Opening day", "tags": ["Events", "events"],
                                        "visibility": visibility, "payload": {"steps": ["Unlock", "Greet"]}})
        self.at("template.publish", {"id": t["id"], "notes": "First"})
        return t

    def test_publish_keeps_versions_and_the_gallery_offers_shared_ones(self):
        t = self.shared()
        self.assertEqual(t["tags"], ["events"])
        self.assertEqual(self.at("kind.list")["items"][0], {"key": "test.checklist", "label": "Checklist"})
        with self.assertRaises(Conflict) as same:
            self.at("template.publish", {"id": t["id"]})
        self.assertEqual(same.exception.code, "nothing_new")
        self.at("template.update", {"id": t["id"], "payload": {"steps": ["Unlock", "Greet", "Pray"]}})
        self.at("template.publish", {"id": t["id"], "notes": "A third step"})
        shown = self.at("template.show", {"id": t["id"]})
        self.assertEqual([v["number"] for v in shown["versions"]], [2, 1])
        self.assertEqual(shown["content"], {"steps": ["Unlock", "Greet", "Pray"]})

        gallery = self.at("gallery.list", {}, self.ben, self.church, "member")["items"]
        self.assertEqual([g["name"] for g in gallery], ["Opening day"])
        seen = self.at("gallery.show", {"id": t["id"]}, self.ben, self.church, "member")
        self.assertEqual(seen["from_place"], "Ana Co")
        self.assertNotIn("draft", seen)
        self.assertEqual(self.at("gallery.list", {"words": "nothing like it"}, self.ben, self.church,
                                 "member")["items"], [])
        self.assertEqual(len(self.at("gallery.list", {"tag": "events"}, self.ben, self.church, "member")["items"]), 1)

    def test_making_from_a_template_records_what_was_made_at_which_version(self):
        t = self.shared()
        made = self.at("template.make", {"template": t["id"], "name": "Sunday"}, self.ben, self.church)
        self.assertEqual((made["version"], made["label"], made["template_name"]), (1, "Sunday", "Opening day"))
        self.assertEqual(self.kind.made[made["thing"]]["place"], self.church.id
                         if hasattr(self.church, "id") else self.id_of(self.church))
        self.assertEqual(self.kind.made[made["thing"]]["steps"], ["Unlock", "Greet"])
        self.assertEqual(len(self.at("made.list", {}, self.ben, self.church)["items"]), 1)
        self.assertEqual(self.at("template.show", {"id": t["id"]})["uses"], 1)
        with self.assertRaises(Invalid) as old:
            self.at("template.make", {"template": t["id"], "version": 9}, self.ben, self.church)
        self.assertEqual(old.exception.fields, {"version": "no_such_version"})

    def test_place_only_templates_stay_home_and_withdrawn_ones_leave_the_gallery(self):
        home = self.shared("place")
        with self.assertRaises(NotFound):
            self.at("gallery.show", {"id": home["id"]}, self.ben, self.church, "member")
        with self.assertRaises(NotFound):
            self.at("template.make", {"template": home["id"]}, self.ben, self.church)
        self.at("template.make", {"template": home["id"]})  # its own place may use it
        out = self.shared()
        self.at("template.withdraw", {"id": out["id"]})
        self.assertEqual(self.at("gallery.list", {}, self.ben, self.church, "member")["items"], [])
        with self.assertRaises(NotFound):  # another place can't touch it
            self.at("template.update", {"id": out["id"], "name": "Mine now"}, self.ben, self.church)
        with self.assertRaises(Conflict) as gone:
            self.at("template.remove", {"id": out["id"]})
        self.assertEqual(gone.exception.code, "template_was_published")

    def test_copying_captures_and_kind_checks(self):
        t = self.shared()
        copy = self.at("template.copy", {"template": t["id"], "name": "Our opening"}, self.ben, self.church)
        self.assertEqual((copy["status"], copy["draft"], copy["copied_from"]),
                         ("draft", {"steps": ["Unlock", "Greet"]}, t["id"]))
        captured = self.at("template.create", {"kind": "test.checklist", "name": "From ours", "source": "lst-1"})
        self.assertEqual(captured["draft"], {"steps": ["Open the doors", "Count the chairs"]})
        with self.assertRaises(Invalid) as bad:
            self.at("template.create", {"kind": "test.checklist", "name": "Empty", "payload": {"steps": []}})
        self.assertEqual(bad.exception.fields, {"payload": "no_steps"})
        with self.assertRaises(Invalid) as kind:
            self.at("template.create", {"kind": "test.unknown", "name": "X"})
        self.assertEqual(kind.exception.fields, {"kind": "unknown_template_kind"})
        with self.assertRaises(Invalid) as big:
            self.at("template.create", {"kind": "test.checklist", "name": "Big",
                                        "payload": {"steps": ["x" * 600_000]}})
        self.assertEqual(big.exception.fields, {"payload": "payload_too_large"})
        empty = self.at("template.create", {"kind": "test.checklist", "name": "Nothing yet"})
        with self.assertRaises(Conflict) as nothing:
            self.at("template.publish", {"id": empty["id"]})
        self.assertEqual(nothing.exception.code, "template_empty")
        self.at("template.remove", {"id": empty["id"]})

    def test_a_kind_can_ask_for_more_than_templates_gives(self):
        t = self.at("template.create", {"kind": "test.locked", "name": "Vault", "visibility": "everyone",
                                        "payload": {"steps": ["a"]}})
        self.at("template.publish", {"id": t["id"]})
        with self.assertRaises(Conflict) as no:
            self.at("template.make", {"template": t["id"]}, self.ben, self.church)
        self.assertEqual(no.exception.code, "may_not_make_this_kind")
        visitor = self.person("Visitor")
        with self.assertRaises(Forbidden):
            self.at("template.create", {"kind": "test.checklist", "name": "Mine"}, visitor, self.church)

    def test_moderators_hide_a_shared_template_until_they_show_it_again(self):
        t, home = self.shared(), self.shared("place")
        mod = self.person("Mod")
        with self.assertRaises(Forbidden):
            self.at("template.hide", {"id": t["id"], "reason": "Bad"}, self.ana, self.root, "platform")
        self.grant(mod, "moderator")
        with self.assertRaises(Invalid):
            self.at("template.hide", {"id": t["id"], "reason": " "}, mod, self.root, "platform")
        with self.assertRaises(NotFound):  # what a place keeps to itself
            self.at("template.hide", {"id": home["id"], "reason": "Bad"}, mod, self.root, "platform")
        self.at("template.hide", {"id": t["id"], "reason": "Not a real checklist"}, mod, self.root, "platform")

        self.assertEqual(self.at("gallery.list", {}, self.ben, self.church, "member")["items"], [])
        for op, data, audience in (("gallery.show", {"id": t["id"]}, "member"),
                                   ("template.make", {"template": t["id"]}, "manage"),
                                   ("template.copy", {"template": t["id"]}, "manage")):
            with self.assertRaises(NotFound):
                self.at(op, data, self.ben, self.church, audience)
        # the place sees why, and a new version or making it private changes nothing
        self.at("template.update", {"id": t["id"], "payload": {"steps": ["New"]}, "visibility": "place"})
        self.at("template.publish", {"id": t["id"]})
        self.at("template.update", {"id": t["id"], "visibility": "everyone"})
        shown = self.at("template.show", {"id": t["id"]})
        self.assertEqual((shown["hidden"], shown["hidden_reason"]), (True, "Not a real checklist"))
        self.assertEqual(self.at("gallery.list", {}, self.ben, self.church, "member")["items"], [])

        hidden = self.at("hidden.list", {}, mod, self.root, "platform")["items"]
        self.assertEqual([(h["name"], h["from_place"]) for h in hidden], [("Opening day", "Ana Co")])
        self.at("template.unhide", {"id": t["id"]}, mod, self.root, "platform")
        self.assertEqual(len(self.at("gallery.list", {}, self.ben, self.church, "member")["items"]), 1)
        with self.assertRaises(Conflict):
            self.at("template.unhide", {"id": t["id"]}, mod, self.root, "platform")
