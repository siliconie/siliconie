"""Types: extending to any depth, hooks resolved like methods, traits, inherited events and permissions, and the
checks that run once every package is installed."""
from typing import ClassVar

from django.test import SimpleTestCase, TestCase

from siliconie.kernel import (ActorRef, ConfigurationError, Contract, Forbidden, Mode, TypeSpec, contract, deliver,
                              plugin)
from siliconie.kernel import types as installed_types
from siliconie.kernel.conformance import TypeConformance
from siliconie.kernel.contracts.registry import Registry
from siliconie.kernel.events import events
from siliconie.kernel.hierarchy import Types
from siliconie.kernel.ids import new_id
from siliconie.kernel.packages import about, installed
from siliconie.kernel.testing import KernelTestCase

from sample.models import Seen


@contract
class Kind(Contract):
    name = "test.kind"
    mode = Mode.ALL
    type: ClassVar[str] = ""

    def label(self) -> str:
        raise NotImplementedError


@plugin("animal")
class AnimalKind(Kind):
    type = "zoo.animal"

    def label(self):
        return "an animal"


@plugin("bird")
class BirdKind(Kind):
    type = "zoo.bird"

    def label(self):
        return "a bird"


@contract
class Trait(Contract):
    name = "test.trait"
    mode = Mode.ALL
    type: ClassVar[str] = ""


@plugin("for_bird")
class BirdTrait(Trait):
    type = "zoo.bird"


def tree(*specs, plugins=(AnimalKind, BirdKind)):
    r = Registry()
    r.declare(Kind)
    r.declare(Trait)
    for p in plugins:
        r.register(p)
    t = Types(r)
    for s in specs:
        t.declare("zoo", s)
    return t


# animal (abstract, hooks test.kind) > bird > parrot > macaw: four levels; bird's plug-in serves parrot and macaw.
ZOO = (TypeSpec("zoo.animal", abstract=True, hooks="test.kind"), TypeSpec("zoo.bird", extends="zoo.animal"),
       TypeSpec("zoo.parrot", extends="zoo.bird"), TypeSpec("zoo.macaw", extends="zoo.parrot"))


class Tree(SimpleTestCase):
    def test_lineage_kinds_and_any_depth(self):
        t = tree(*ZOO)
        t.check({"zoo": {}})
        self.assertEqual(t.lineage("zoo.macaw"), ["zoo.macaw", "zoo.parrot", "zoo.bird", "zoo.animal"])
        self.assertTrue(t.is_a("zoo.macaw", "zoo.animal"))
        self.assertFalse(t.is_a("zoo.animal", "zoo.bird"))
        self.assertEqual(t.children("zoo.bird"), ["zoo.parrot"])
        self.assertEqual(t.descendants("zoo.animal"), ["zoo.bird", "zoo.macaw", "zoo.parrot"])
        self.assertEqual(t.kinds("zoo.animal"), ["zoo.bird", "zoo.macaw", "zoo.parrot"])  # not the abstract one
        self.assertEqual(t.kinds("zoo.bird"), ["zoo.bird", "zoo.macaw", "zoo.parrot"])

    def test_a_hook_resolves_up_the_tree_like_a_method(self):
        t = tree(*ZOO)
        self.assertEqual(t.resolve("test.kind", "zoo.macaw").label(), "a bird")
        self.assertEqual(t.resolve("test.kind", "zoo.animal").label(), "an animal")
        self.assertEqual(t.hooks("zoo.macaw"), ["test.kind"])

    def test_a_concrete_type_must_supply_its_hooks(self):
        t = tree(*ZOO, plugins=())  # nobody serves test.kind
        with self.assertRaisesRegex(ConfigurationError, "needs a plug-in of 'test.kind'"):
            t.check({"zoo": {}})

    def test_traits_are_inherited(self):
        t = tree(*ZOO, plugins=(AnimalKind, BirdKind, BirdTrait))
        t.implement("zoo", "zoo.bird", ["test.trait"])
        t.check({"zoo": {}})
        self.assertTrue(t.implements("zoo.macaw", "test.trait"))
        self.assertFalse(t.implements("zoo.animal", "test.trait"))
        self.assertEqual(t.implementers("test.trait"), ["zoo.bird", "zoo.macaw", "zoo.parrot"])

    def test_serving_answers_only_for_types_declared_to_implement_the_trait(self):
        t = tree(*ZOO, plugins=(AnimalKind, BirdKind, BirdTrait))
        self.assertIsNone(t.serving("test.trait", "zoo.macaw"))  # a plug-in serves birds, but nobody said so
        t.implement("zoo", "zoo.bird", ["test.trait"])
        self.assertIsInstance(t.serving("test.trait", "zoo.macaw"), BirdTrait)  # the nearest ancestor's
        self.assertIsNone(t.serving("test.trait", "zoo.animal"))
        self.assertEqual(t.served("test.trait"), ["zoo.bird", "zoo.macaw", "zoo.parrot"])
        other = BirdTrait()
        with t.contracts.use("test.trait", other):  # test overrides are what is in use
            self.assertIs(t.serving("test.trait", "zoo.bird"), other)

    def test_types_declared_for_a_block_are_forgotten_after(self):
        t = tree(*ZOO)
        with t.use("pen", TypeSpec("pen.cage"), implements={"pen.cage": ["test.trait"]}):
            self.assertTrue(t.known("pen.cage"))
            self.assertTrue(t.implements("pen.cage", "test.trait"))
        self.assertFalse(t.known("pen.cage"))
        self.assertEqual(t.traits("pen.cage"), set())

    def test_a_trait_without_a_plugin_is_refused(self):
        t = tree(*ZOO)
        t.implement("zoo", "zoo.bird", ["test.trait"])
        with self.assertRaisesRegex(ConfigurationError, "no plug-in of 'test.trait'"):
            t.check({"zoo": {}})

    def test_a_missing_parent_is_refused(self):
        t = tree(TypeSpec("zoo.fish", extends="zoo.animal"))
        with self.assertRaisesRegex(ConfigurationError, "which no installed package declares"):
            t.check({"zoo": {}})

    def test_a_circle_is_refused(self):
        t = tree(TypeSpec("zoo.a", extends="zoo.b"), TypeSpec("zoo.b", extends="zoo.a"))
        with self.assertRaisesRegex(ConfigurationError, "in a circle"):
            t.check({"zoo": {}})

    def test_extending_another_package_needs_requiring_it(self):
        t = tree(*ZOO)
        t.declare("farm", TypeSpec("hen", extends="zoo.bird"))
        with self.assertRaisesRegex(ConfigurationError, "must require zoo"):
            t.check({"zoo": {}, "farm": {}})
        t.check({"zoo": {}, "farm": {"zoo": ">=1"}})
        self.assertEqual(t.resolve("test.kind", "hen").label(), "a bird")

    def test_parent_version_must_match(self):
        t = tree(*ZOO[:2], TypeSpec("zoo.owl", extends="zoo.bird", parent_version=2))
        with self.assertRaisesRegex(ConfigurationError, "written for zoo.bird version 2"):
            t.check({"zoo": {}})

    def test_names(self):
        t = Types(Registry())
        with self.assertRaisesRegex(ConfigurationError, "must start with 'zoo.'"):
            t.declare("zoo", TypeSpec("farm.cow"))
        with self.assertRaisesRegex(ConfigurationError, "kernel's own"):
            t.declare("zoo", TypeSpec("system"))
        t.declare("zoo", TypeSpec("cow"))  # a name with no dot is free, but unique
        with self.assertRaisesRegex(ConfigurationError, "two types are named 'cow'"):
            t.declare("farm", TypeSpec("cow"))

    def test_permissions_fall_under_others_at_any_depth(self):
        t = Types(Registry())
        t.cover("zoo", "zoo.macaw.feed", "zoo.parrot.feed")
        t.cover("zoo", "zoo.parrot.feed", "zoo.bird.feed")
        self.assertEqual(t.covering("zoo.macaw.feed"), ["zoo.macaw.feed", "zoo.parrot.feed", "zoo.bird.feed"])
        with self.assertRaises(ConfigurationError):
            t.cover("zoo", "farm.cow.feed", "zoo.bird.feed")  # not its own


class ActorKinds(SimpleTestCase):
    def test_only_the_kernels_own_kinds_until_actor_is_declared(self):
        t = Types(Registry())
        self.assertEqual(t.actor_kinds(), frozenset({"anonymous", "system"}))
        self.assertTrue(t.is_actor_kind("system"))
        self.assertFalse(t.is_actor_kind("person"))
        self.assertFalse(t.is_actor_kind("device"))

    def test_actor_subtypes_become_the_kinds(self):
        r = Registry()
        t = Types(r)
        t.declare("actor", TypeSpec("actor", abstract=True))
        t.declare("actor", TypeSpec("person", extends="actor"))
        t.declare("device", TypeSpec("device", extends="actor"))
        t.declare("device", TypeSpec("device.tracker", extends="device"))
        self.assertEqual(t.actor_kinds(), frozenset({"anonymous", "system", "person", "device", "device.tracker"}))
        self.assertTrue(t.is_actor_kind("device.tracker"))
        self.assertFalse(t.is_actor_kind("actor"))  # abstract
        self.assertFalse(t.is_actor_kind("service"))  # no package declares it here

    def test_actor_ref_uses_the_installed_kinds(self):
        person = ActorRef(new_id(), "person")  # the sample package declares actor > person
        self.assertTrue(person.is_a("person") and person.is_a("actor"))
        self.assertFalse(ActorRef(new_id(), "system").is_a("person"))
        with self.assertRaises(ValueError):
            ActorRef(new_id(), "device")


class Installed(SimpleTestCase):
    """The sample package's tree, as loaded with every package: shape > polygon > square, shape > circle."""

    def test_the_tree_is_loaded_and_checked(self):
        self.assertEqual(installed_types.kinds("sample.shape"), ["sample.circle", "sample.square"])
        self.assertEqual(installed_types.resolve("sample.shape_kind", "sample.square").corners(), 4)
        self.assertTrue(installed_types.implements("sample.square", "sample.drawable"))
        out = about(installed["sample"])
        self.assertEqual([t["name"] for t in out["types"]],
                         ["sample.shape", "sample.polygon", "sample.square", "sample.circle", "actor", "person"])
        self.assertEqual(out["types"][0]["implements"], ["sample.drawable"])

    def test_an_event_hears_the_events_that_extend_it(self):
        self.assertEqual(events.lineage("sample.note.pinned"), ["sample.note.pinned", "sample.note.created"])
        self.assertEqual([f.__name__ for f in events.listeners("sample.note.pinned")], ["remember"])

    def test_an_extending_event_must_subclass_its_base(self):
        from siliconie.kernel.events import Events, event

        @event("t.base")
        class Base:
            a: int

        @event("t.child", extends="t.base")
        class Child:  # not a subclass
            a: int

        e = Events()
        e.declare(Base)
        e.declare(Child)
        with self.assertRaisesRegex(ConfigurationError, "must subclass"):
            e.check()


class SquareConforms(TypeConformance, TestCase):
    base = "sample.shape"
    subtype = "sample.square"

    def test_square_has_corners(self):
        self.assertEqual(self.hook("sample.shape_kind").corners(), 4)


class Inherited(KernelTestCase):
    def setUp(self):
        super().setUp()
        self.org = self.directory.add("organisation")
        self.token, self.actor = self.auth.issue()

    def test_listeners_of_the_base_event_hear_the_subtype_event(self):
        self.grants.grant(self.actor, "sample.note.create", self.org)
        self.call("sample.note.create", {"title": "Pinned", "pinned": True}, token=self.token, container=self.org)
        self.assertEqual(deliver(), 1)
        self.assertTrue(Seen.objects.filter(title="Pinned").exists())

    def test_holding_the_permission_above_grants_the_one_below(self):
        self.grants.grant(self.actor, "sample.note.delete", self.org)
        out = self.call("sample.note.archive", {"id": str(new_id())}, token=self.token, container=self.org)
        self.assertEqual(out.data, {"archived": False})

    def test_holding_the_one_below_does_not_grant_the_one_above(self):
        self.grants.grant(self.actor, "sample.note.archive", self.org)
        self.call("sample.note.archive", {"id": str(new_id())}, token=self.token, container=self.org)
        with self.assertRaises(Forbidden):
            self.call("sample.note.delete", {"id": str(new_id())}, token=self.token, container=self.org)
