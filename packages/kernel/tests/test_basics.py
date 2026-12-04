from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal
from uuid import UUID

from django.test import SimpleTestCase

from siliconie.kernel import ActorRef, ContainerRef, Invalid, new_id
from siliconie.kernel.contracts import Contract, Mode, Registry, contract, plugin
from siliconie.kernel.errors import ConfigurationError, Forbidden
from siliconie.kernel.schema import dump, fingerprint, load


@dataclass
class Address:
    city: str
    code: str | None = None


@dataclass
class Person:
    name: str
    age: int
    tags: list[str] = field(default_factory=list)
    address: Address | None = None
    kind: Literal["a", "b"] = "a"
    born: datetime | None = None
    ref: UUID | None = None


class IdsAndRefs(SimpleTestCase):
    def test_ids_are_uuid7_and_ordered(self):
        ids = [new_id() for _ in range(50)]
        self.assertTrue(all(i.version == 7 for i in ids))
        self.assertEqual(len(set(ids)), 50)

    def test_actor_kinds(self):
        with self.assertRaises(ValueError):
            ActorRef(new_id(), "robot")
        with self.assertRaises(ValueError):
            ActorRef(None, "person")
        with self.assertRaises(ValueError):
            ActorRef(new_id(), "anonymous")

    def test_container_path_ends_with_itself(self):
        a, b = new_id(), new_id()
        ContainerRef(b, "team", (a, b), boundary=a)
        with self.assertRaises(ValueError):
            ContainerRef(b, "team", (a,), boundary=a)
        with self.assertRaises(ValueError):
            ContainerRef(b, "team", (a, b), boundary=new_id())


class Schema(SimpleTestCase):
    def test_reads_nested_input(self):
        p = load(Person, {"name": "Asha", "age": 30, "tags": ["x"], "address": {"city": "Dodoma"},
                          "born": "2000-01-01T00:00:00+03:00", "ref": str(UUID(int=1))})
        self.assertEqual(p.address.city, "Dodoma")
        self.assertEqual(p.ref, UUID(int=1))

    def test_collects_every_problem(self):
        with self.assertRaises(Invalid) as caught:
            load(Person, {"age": True, "tags": ["x", 2], "address": {"town": "x"}, "kind": "c", "extra": 1,
                          "born": "2000-01-01T00:00:00"})
        self.assertEqual(caught.exception.fields, {
            "name": "required", "age": "integer_expected", "tags.1": "text_expected",
            "address.town": "unknown_field", "address.city": "required", "kind": "not_allowed",
            "extra": "unknown_field", "born": "timezone_required"})

    def test_dump_and_fingerprint(self):
        out = dump({"id": UUID(int=5), "when": datetime(2026, 1, 1), "people": [Address("x")]})
        self.assertEqual(out["people"], [{"city": "x", "code": None}])
        self.assertEqual(fingerprint({"a": 1, "b": 2}), fingerprint({"b": 2, "a": 1}))

    def test_error_shape(self):
        body = Forbidden().to_dict(request_id=UUID(int=1))
        self.assertEqual(body["error"]["code"], "forbidden")
        self.assertEqual(body["error"]["status"], 403)


@contract
class Greeter(Contract):
    name = "test.greeter"
    mode = Mode.ONE

    def greet(self) -> str:
        raise NotImplementedError


@plugin("plain", default=True)
class Plain(Greeter):
    def greet(self):
        return "hello"


@plugin("loud")
class Loud(Greeter):
    def greet(self):
        return "HELLO"


@plugin("old")
class Old(Greeter):
    contract_version = 0


class Registries(SimpleTestCase):
    def setUp(self):
        self.r = Registry()
        self.r.declare(Greeter)

    def test_default_plugin_is_used(self):
        self.r.register(Plain)
        self.r.register(Loud)
        self.assertEqual(self.r.one("test.greeter").greet(), "hello")

    def test_one_needs_exactly_one(self):
        with self.assertRaises(ConfigurationError):
            self.r.one("test.greeter")
        self.r.register(Loud)

        @plugin("quiet")
        class Quiet(Greeter):
            pass

        self.r.register(Quiet)
        with self.assertRaises(ConfigurationError):
            self.r.one("test.greeter")

    def test_settings_choose_the_plugin(self):
        self.r.register(Plain)
        self.r.register(Loud)
        with self.settings(SILICONIE={"plugins": {"test.greeter": "loud"}}):
            self.assertEqual(self.r.one("test.greeter").greet(), "HELLO")

    def test_wrong_contract_version_is_refused(self):
        with self.assertRaises(ConfigurationError):
            self.r.register(Old)

    def test_duplicate_names_are_refused(self):
        self.r.register(Plain)

        @plugin("plain")
        class Other(Greeter):
            pass

        with self.assertRaises(ConfigurationError):
            self.r.register(Other)

    def test_override_for_tests(self):
        self.r.register(Plain)
        with self.r.use("test.greeter", Loud()):
            self.assertEqual(self.r.one("test.greeter").greet(), "HELLO")
        self.assertEqual(self.r.one("test.greeter").greet(), "hello")
