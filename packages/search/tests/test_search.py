from contextlib import ExitStack

from siliconie.kernel import Forbidden, Invalid, NotFound, TypeSpec, registry, types
from siliconie.kernel.testing import AttackTests, LayerTests
from siliconie.search.interface import api as search
from siliconie.search.interface.api import Found, Source

from support import SearchTestCase

NOTE = "test.note"


class Notes(Source):
    type = NOTE
    label = "Notes"
    permission = "search.manage"  # only owners hold it in these tests

    def __init__(self):
        self.notes = {}

    def everything(self, place):
        return [Found(source_id=k, title=t, body=b) for k, (p, t, b) in self.notes.items() if p == place]


class Layers(LayerTests):
    package = "siliconie.search"


class Attacks(AttackTests):
    packages = ["search"]


class Searching(SearchTestCase):
    def setUp(self):
        super().setUp()
        self.notes = Notes()
        stack = ExitStack()
        stack.enter_context(types.use("test", TypeSpec(NOTE), implements={NOTE: ["search.source"]}))
        stack.enter_context(registry.use("search.source", self.notes))
        self.addCleanup(stack.close)
        self.boss, self.shop = self.owner("Boss")
        self.other, self.elsewhere = self.owner("Other")
        self.asha = self.person("Asha")
        self.join(self.asha, self.shop)
        self.grant(self.asha, "manager", self.shop)
        self.place = self.id_of(self.shop)

    def find(self, q, who=None, **more):
        return [x["title"] for x in self.call("search.find", {"q": q, **more}, who or self.boss, self.shop)["items"]]

    def test_every_word_matches_title_first_and_only_what_you_may_see(self):
        search.put(self.place, "test.item", "1", title="Green tea", body="leaves from Lushoto", permission="search.find")
        search.put(self.place, "test.item", "2", title="Black coffee", body="goes well with green tea",
                   permission="search.find")
        search.put(self.place, "test.secret", "3", title="Tea supplier contract", permission="search.manage")
        search.put(self.id_of(self.elsewhere), "test.item", "4", title="Tea elsewhere", permission="search.find")
        self.assertEqual(self.find("tea")[-1], "Black coffee")  # titles first
        self.assertEqual(self.find("green tea"), ["Green tea", "Black coffee"])
        self.assertEqual(set(self.find("tea", self.asha)), {"Green tea", "Black coffee"})  # not the contract
        self.assertEqual(self.find("tea", types=["test.secret"]), ["Tea supplier contract"])
        search.put(self.place, "test.item", "1", title="Green tea, loose", permission="search.find")
        self.assertEqual(self.find("loose"), ["Green tea, loose"])
        search.remove("test.item", "2")
        self.assertEqual(self.find("coffee"), [])
        with self.assertRaises(Invalid):
            self.find("a")

    def test_members_find_only_what_is_public(self):
        member = self.person("Juma")
        self.join(member, self.shop)
        search.put(self.place, "test.item", "1", title="Opening hours", public=True)
        search.put(self.place, "test.item", "2", title="Opening stock count", permission="search.find")
        got = self.call("search.public", {"q": "opening"}, member, self.shop, audience="member")["items"]
        self.assertEqual([x["title"] for x in got], ["Opening hours"])
        with self.assertRaises(Forbidden):
            self.call("search.find", {"q": "opening"}, member, self.shop)

    def test_rebuilding_from_a_source(self):
        self.notes.notes = {"a": (self.place, "Call the bank", "about the loan"),
                            "b": (self.place, "Order sugar", ""),
                            "c": (self.id_of(self.elsewhere), "Not ours", "bank")}
        got = self.call("search.reindex", {}, self.boss, self.shop)
        self.assertEqual(got["indexed"], {NOTE: 2})
        self.assertEqual(self.find("bank"), ["Call the bank"])
        self.notes.notes.pop("a")
        self.call("search.reindex", {"type": NOTE}, self.boss, self.shop)
        self.assertEqual(self.find("bank"), [])
        sources = self.call("search.sources", {}, self.boss, self.shop)["items"]
        self.assertEqual([(s["type"], s["count"]) for s in sources], [(NOTE, 1)])
        with self.assertRaises(NotFound):
            self.call("search.reindex", {"type": "test.none"}, self.boss, self.shop)
        with self.assertRaises(Forbidden):
            self.call("search.reindex", {}, self.asha, self.shop)
