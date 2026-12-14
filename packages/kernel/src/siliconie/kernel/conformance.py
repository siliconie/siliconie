"""Conformance suites: the tests every implementation of a kernel contract must pass. A plug-in author mixes the
suite into a Django test case and says how to build the plug-in:

    from django.test import TestCase
    from siliconie.kernel.conformance import CacheConformance

    class RedisCacheConforms(CacheConformance, TestCase):
        def make(self):
            return RedisCache()

The kernel runs the same suites against its own built-ins, so a replacement behaves as the kernel expects.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from django.utils import timezone

from .context import Context
from .errors import Conflict
from .ids import new_id
from .refs import ActorRef, ContainerRef


def _container(parent: ContainerRef | None = None) -> ContainerRef:
    cid = new_id()
    path = (parent.path if parent else ()) + (cid,)
    return ContainerRef(id=cid, kind="test", path=path, boundary=parent.boundary if parent else cid)


def _ctx(actor: ActorRef | None = None, container: ContainerRef | None = None) -> Context:
    return Context(actor=actor or ActorRef(new_id(), "person"), container=container or _container(),
                   request_id=new_id(), now=timezone.now())


class Conformance:
    """Base of every suite. ``make`` returns the plug-in under test."""

    def make(self) -> Any:
        raise NotImplementedError("return the plug-in under test")

    def setUp(self) -> None:
        super().setUp()  # type: ignore[misc]
        self.subject = self.make()


class CacheConformance(Conformance):
    def test_cache_get_set_delete(self) -> None:
        key = f"conformance:{new_id()}"
        self.assertIsNone(self.subject.get(key))
        self.subject.set(key, {"a": [1, 2]}, 60)
        self.assertEqual(self.subject.get(key), {"a": [1, 2]})
        self.subject.delete(key)
        self.assertIsNone(self.subject.get(key))

    def test_cache_incr_counts_from_one(self) -> None:
        key = f"conformance:{new_id()}"
        self.assertEqual(self.subject.incr(key), 1)
        self.assertEqual(self.subject.incr(key), 2)

    def test_cache_clear_forgets_everything(self) -> None:
        key = f"conformance:{new_id()}"
        self.subject.set(key, 1, 60)
        self.subject.clear()
        self.assertIsNone(self.subject.get(key))


class RateLimiterConformance(Conformance):
    def test_limiter_allows_up_to_the_limit(self) -> None:
        key = f"conformance:{new_id()}"
        self.assertEqual([self.subject.hit(key, 3, 60) for _ in range(4)], [True, True, True, False])

    def test_limiter_counts_keys_apart(self) -> None:
        a, b = f"conformance:{new_id()}", f"conformance:{new_id()}"
        self.assertTrue(self.subject.hit(a, 1, 60))
        self.assertTrue(self.subject.hit(b, 1, 60))
        self.assertFalse(self.subject.hit(a, 1, 60))


class IdempotencyStoreConformance(Conformance):
    def test_idempotency_recalls_what_was_remembered(self) -> None:
        ctx = _ctx()
        self.assertIsNone(self.subject.recall(ctx, "k", "op", "f"))
        self.subject.remember(ctx, "k", "op", "f", {"id": 1})
        self.assertEqual(self.subject.recall(ctx, "k", "op", "f"), {"response": {"id": 1}})

    def test_idempotency_refuses_a_reused_key(self) -> None:
        ctx = _ctx()
        self.subject.remember(ctx, "k", "op", "f", None)
        with self.assertRaises(Conflict):
            self.subject.recall(ctx, "k", "op", "other")
        with self.assertRaises(Conflict):
            self.subject.recall(ctx, "k", "other.op", "f")
        with self.assertRaises(Conflict):
            self.subject.remember(ctx, "k", "op", "f", None)

    def test_idempotency_keys_belong_to_one_actor_in_one_container(self) -> None:
        ctx = _ctx()
        self.subject.remember(ctx, "k", "op", "f", 1)
        self.assertIsNone(self.subject.recall(_ctx(container=ctx.container), "k", "op", "f"))
        self.assertIsNone(self.subject.recall(_ctx(actor=ctx.actor), "k", "op", "f"))


class AuditSinkConformance(Conformance):
    def entry(self, chain: UUID, **kw: Any) -> Any:
        from .audit import AuditEntry

        return AuditEntry(at=timezone.now(), operation="conformance.op", outcome="ok", request_id=new_id(),
                          channel="test", chain=chain, **kw)

    def test_audit_chain_verifies(self) -> None:
        chain = new_id()
        for i in range(3):
            self.subject.write(self.entry(chain, resource_id=str(i), changed=("title",)))
        self.assertTrue(self.subject.verify(chain))

    def test_audit_empty_chain_verifies(self) -> None:
        self.assertTrue(self.subject.verify(new_id()))


class EventBusConformance(Conformance):
    def test_event_bus_publishes_and_delivers(self) -> None:
        event_id = self.subject.publish(_ctx(), "conformance.happened", 1, {"n": 1})
        self.assertIsInstance(event_id, UUID)
        self.assertGreaterEqual(self.subject.deliver(), 0)


class SecretStoreConformance(Conformance):
    def test_secrets_are_kept_per_container(self) -> None:
        org, other = _container(), _container()
        info = self.subject.put(org.id, "api_key", "s3cret", None)
        self.assertEqual((info.name, info.container), ("api_key", org.id))
        self.assertEqual(self.subject.get(org, "api_key"), "s3cret")
        self.assertIsNone(self.subject.get(other, "api_key"))
        self.assertEqual([i.name for i in self.subject.list(org.id)], ["api_key"])

    def test_the_nearest_container_wins(self) -> None:
        org = _container()
        team = _container(org)
        self.subject.put(org.id, "api_key", "org", None)
        self.assertEqual(self.subject.get(team, "api_key"), "org")
        self.subject.put(team.id, "api_key", "team", None)
        self.assertEqual(self.subject.get(team, "api_key"), "team")
        self.assertEqual(self.subject.get(org, "api_key"), "org")

    def test_secrets_can_be_deleted(self) -> None:
        org = _container()
        self.subject.put(org.id, "api_key", "x", None)
        self.assertTrue(self.subject.delete(org.id, "api_key"))
        self.assertFalse(self.subject.delete(org.id, "api_key"))
        self.assertIsNone(self.subject.get(org, "api_key"))


class SigningKeysConformance(Conformance):
    def test_signatures_verify_only_their_data_and_purpose(self) -> None:
        sig = self.subject.sign("conformance.a", b"data")
        self.assertTrue(self.subject.verify("conformance.a", b"data", sig))
        self.assertFalse(self.subject.verify("conformance.a", b"other", sig))
        self.assertFalse(self.subject.verify("conformance.b", b"data", sig))
        self.assertFalse(self.subject.verify("conformance.a", b"data", "garbage"))
        self.assertFalse(self.subject.verify("conformance.a", b"data", ""))

    def test_old_keys_verify_during_the_grace_period(self) -> None:
        old = self.subject.sign("conformance.r", b"data")
        self.subject.rotate("conformance.r", grace=timedelta(days=1))
        new = self.subject.sign("conformance.r", b"data")
        self.assertNotEqual(old, new)
        self.assertTrue(self.subject.verify("conformance.r", b"data", old))
        self.assertTrue(self.subject.verify("conformance.r", b"data", new))

    def test_old_keys_stop_after_the_grace_period(self) -> None:
        old = self.subject.sign("conformance.g", b"data")
        self.subject.rotate("conformance.g", grace=timedelta(0))
        self.assertFalse(self.subject.verify("conformance.g", b"data", old))


class JobQueueConformance(Conformance):
    operation = "kernel.delivery.dispatch"  # any installed operation; the job never runs in these tests

    def spec(self, **kw: Any) -> Any:
        from .jobs import JobSpec

        kw.setdefault("run_at", timezone.now() + timedelta(days=1))
        return JobSpec(operation=self.operation, input={}, container=new_id(), **kw)

    def test_jobs_wait_for_their_time(self) -> None:
        self.subject.enqueue(self.spec())
        self.assertEqual(self.subject.run_due(), 0)

    def test_a_waiting_key_is_not_queued_twice(self) -> None:
        first = self.subject.enqueue(self.spec(key="conformance"))
        self.assertEqual(self.subject.enqueue(self.spec(key="conformance")), first)

    def test_jobs_can_be_cancelled_once(self) -> None:
        job = self.subject.enqueue(self.spec())
        self.assertTrue(self.subject.cancel(job))
        self.assertFalse(self.subject.cancel(job))


class AuthenticationConformance(Conformance):
    """``valid()`` returns credentials this plug-in accepts and the actor id they prove."""

    def valid(self) -> tuple[Any, UUID]:
        raise NotImplementedError

    def test_credentials_it_does_not_recognise_are_left_to_others(self) -> None:
        from .contracts import Credentials

        self.assertIsNone(self.subject.authenticate(Credentials({"x-conformance": "1"})))

    def test_valid_credentials_prove_their_actor(self) -> None:
        credentials, actor_id = self.valid()
        actor = self.subject.authenticate(credentials)
        self.assertIsInstance(actor, ActorRef)
        self.assertEqual(actor.id, actor_id)
        self.assertFalse(actor.anonymous or actor.system)


class ContainerDirectoryConformance(Conformance):
    """``existing()`` returns the id of a container the directory knows."""

    def existing(self) -> UUID:
        raise NotImplementedError

    def test_unknown_containers_are_none(self) -> None:
        self.assertIsNone(self.subject.resolve(new_id()))

    def test_a_container_knows_its_place(self) -> None:
        cid = self.existing()
        ref = self.subject.resolve(cid)
        self.assertEqual(ref.id, cid)
        self.assertEqual(ref.path[-1], cid)
        self.assertIn(ref.boundary, ref.path)


class AuthorizerConformance(Conformance):
    def test_it_never_allows_what_it_does_not_know(self) -> None:
        decision = self.subject.decide(_ctx(), "conformance.unknown.permission", None)
        self.assertTrue(decision is None or not decision.allowed)


class TypeConformance:
    """The checks every subtype passes, at any depth. A base package subclasses it with its own behaviour tests
    (``ActorConformance``); a subtype package mixes that into a test case and names itself:

        class PersonConforms(ActorConformance, TestCase):
            base = "actor"
            subtype = "person"

    It checks the subtype is declared under the base, is something that can be made, supplies a plug-in for every
    hook on its way up (its own or an ancestor's), and has a plug-in for every trait it says it implements.
    ``hook(contract)`` gives the subtype's plug-in for a hook, for the base's own tests to call."""

    base: str = ""
    subtype: str = ""

    def hook(self, contract: str) -> Any:
        from .hierarchy import types

        found = types.resolve(contract, self.subtype)
        if found is None:
            raise AssertionError(f"no plug-in of {contract} serves {self.subtype!r} or a type it extends")
        return found

    def test_type_is_declared_under_its_base(self) -> None:
        from .hierarchy import types

        found = types.get(self.subtype)
        self.assertIsNotNone(found, f"no installed package declares the type {self.subtype!r}")  # type: ignore
        self.assertTrue(types.is_a(self.subtype, self.base),  # type: ignore[attr-defined]
                        f"{self.subtype!r} does not extend {self.base!r}")
        self.assertIn(self.subtype, types.kinds(self.base),  # type: ignore[attr-defined]
                      f"{self.subtype!r} is abstract: nothing can be made of it")

    def test_type_supplies_every_hook(self) -> None:
        from .hierarchy import types

        for contract in types.hooks(self.subtype):
            self.hook(contract)

    def test_type_serves_every_trait(self) -> None:
        from .hierarchy import types

        for trait in types.traits(self.subtype):
            self.assertIsNotNone(types.resolve(trait, self.subtype),  # type: ignore[attr-defined]
                                 f"{self.subtype!r} implements {trait!r}, but no plug-in serves it")
