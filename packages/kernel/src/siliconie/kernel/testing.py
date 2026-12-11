"""Helpers for testing packages built on the kernel.

``KernelTestCase`` replaces the identity, container and authority contracts with simple doubles, so a package
can be tested without the core packages. ``AttackTests`` generates security tests for every installed operation.
"""
from __future__ import annotations

import secrets
import unittest
from contextlib import ExitStack
from typing import Any
from uuid import UUID

from django.test import SimpleTestCase, TestCase

from .contracts import (ALLOW, Authentication, Authorizer, ContainerDirectory, Credentials, Decision, Entitlements,
                        plugin, registry)
from .errors import Unauthenticated
from .ids import new_id
from .operations import operations
from .pipeline import Request, Response, execute
from .refs import ActorRef, ContainerRef, ResourceRef


@plugin("static")
class StaticDirectory(ContainerDirectory):
    """Containers kept in memory."""

    def __init__(self) -> None:
        self.containers: dict[UUID, ContainerRef] = {}

    def add(self, kind: str = "organisation", *, parent: ContainerRef | None = None, isolating: bool = True,
            active: bool = True) -> ContainerRef:
        cid = new_id()
        path = (parent.path if parent else ()) + (cid,)
        boundary = cid if isolating or parent is None else parent.boundary
        ref = ContainerRef(id=cid, kind=kind, path=path, boundary=boundary, active=active)
        self.containers[cid] = ref
        return ref

    def resolve(self, container_id: UUID) -> ContainerRef | None:
        return self.containers.get(container_id)


@plugin("tokens")
class TokenAuthentication(Authentication):
    """Bearer tokens kept in memory."""

    def __init__(self) -> None:
        self.tokens: dict[str, ActorRef] = {}

    def issue(self, kind: str = "person") -> tuple[str, ActorRef]:
        token = secrets.token_urlsafe(16)
        actor = ActorRef(new_id(), kind, proof="token")
        self.tokens[token] = actor
        return token, actor

    def authenticate(self, credentials: Credentials) -> ActorRef | None:
        header = credentials.get("authorization")
        if not header.startswith("Bearer "):
            return None
        actor = self.tokens.get(header.removeprefix("Bearer "))
        if actor is None:
            raise Unauthenticated(code="invalid_token")
        return actor


@plugin("grants")
class GrantAuthorizer(Authorizer):
    """Allows what was granted: a permission to an actor in a container. Has no opinion otherwise."""

    def __init__(self) -> None:
        self.grants: set[tuple[UUID | None, str, UUID]] = set()

    def grant(self, actor: ActorRef, permission: str, container: ContainerRef) -> None:
        """Grant a permission to an actor; the anonymous actor stands for anyone, signed in or not."""
        self.grants.add((actor.id, permission, container.id))

    def decide(self, ctx: Any, permission: str, resource: ResourceRef | None) -> Decision | None:
        if (ctx.actor.id, permission, ctx.container.id) in self.grants:
            return ALLOW
        if (None, permission, ctx.container.id) in self.grants:
            return ALLOW
        return None


@plugin("unlicensed")
class Unlicensed(Entitlements):
    """Entitles nothing: every operation outside the licence."""

    def entitled(self, ctx: Any, operation: str) -> bool | None:
        return False


@plugin("refuse")
class RefuseAuthorizer(Authorizer):
    """Refuses the permissions it is given."""

    def __init__(self, *permissions: str) -> None:
        self.permissions = set(permissions)

    def decide(self, ctx: Any, permission: str, resource: ResourceRef | None) -> Decision | None:
        return Decision(False, "refused in tests") if permission in self.permissions else None


class KernelTestCase(TestCase):
    """A test case with in-memory doubles for authentication, containers and authorization."""

    def setUp(self) -> None:
        super().setUp()
        self.directory = StaticDirectory()
        self.auth = TokenAuthentication()
        self.grants = GrantAuthorizer()
        self._stack = ExitStack()
        self._stack.enter_context(registry.use("kernel.container_directory", self.directory))
        self._stack.enter_context(registry.use("kernel.authentication", self.auth))
        self._stack.enter_context(registry.use("kernel.authorizer", self.grants))
        self.addCleanup(self._stack.close)
        registry.one("kernel.cache").clear()  # the database rolls back between tests; the cache must too
        limiter = registry.one("kernel.rate_limiter")
        if hasattr(limiter, "reset"):
            limiter.reset()

    def call(self, operation: str, data: dict[str, Any] | None = None, *, token: str | None = None,
             container: ContainerRef | UUID | str | None = None, key: str = "", address: str = "") -> Response:
        values = {"authorization": f"Bearer {token}"} if token else {}
        cid = container.id if isinstance(container, ContainerRef) else container
        return execute(Request(operation=operation, input=data, container=cid,
                               credentials=Credentials(values, address), idempotency_key=key))


class AttackTests(KernelTestCase):
    """Generated security tests, run against every installed operation. A package gets them by subclassing:

        class NotesAttacks(AttackTests):
            packages = ["notes"]
    """

    packages: list[str] = []

    def _ops(self):
        found = [op for op in operations.all() if not self.packages or op.package in self.packages]
        self.assertTrue(found, "no operations to attack")
        return found

    def test_no_actor_is_refused(self) -> None:
        org = self.directory.add()
        for op in self._ops():
            if op.anonymous:
                continue
            with self.subTest(op=op.name):
                with self.assertRaises(Unauthenticated):
                    self.call(op.name, {}, container=org)

    def test_unknown_token_is_refused(self) -> None:
        org = self.directory.add()
        for op in self._ops():
            with self.subTest(op=op.name):
                with self.assertRaises(Unauthenticated):
                    self.call(op.name, {}, token="not-a-token", container=org)

    def test_actor_without_permission_is_refused(self) -> None:
        from .errors import Forbidden, Invalid

        org = self.directory.add()
        token, _ = self.auth.issue()
        for op in self._ops():
            with self.subTest(op=op.name):
                # Either the input is refused first, or authorization refuses; it never runs.
                with self.assertRaises((Forbidden, Invalid)):
                    self.call(op.name, {}, token=token, container=org)

    def test_permission_in_another_container_does_not_carry_over(self) -> None:
        from .errors import Forbidden, Invalid

        home, other = self.directory.add(), self.directory.add()
        token, actor = self.auth.issue()
        for op in self._ops():
            self.grants.grant(actor, op.permission, home)
            with self.subTest(op=op.name):
                with self.assertRaises((Forbidden, Invalid)):
                    self.call(op.name, {}, token=token, container=other)

    def test_unknown_fields_are_refused(self) -> None:
        from .errors import Invalid

        org = self.directory.add()
        token, actor = self.auth.issue()
        for op in self._ops():
            self.grants.grant(actor, op.permission, org)
            with self.subTest(op=op.name):
                with self.assertRaises(Invalid) as caught:
                    self.call(op.name, {"__unknown__": 1}, token=token, container=org)
                self.assertEqual(caught.exception.fields.get("__unknown__"), "unknown_field")

    def test_missing_container_is_refused(self) -> None:
        from .errors import Invalid, NotFound

        token, _ = self.auth.issue()
        for op in self._ops():
            with self.subTest(op=op.name):
                with self.assertRaises(Invalid):
                    self.call(op.name, {}, token=token, container=None)
                with self.assertRaises(NotFound):
                    self.call(op.name, {}, token=token, container=new_id())


class LayerTests(SimpleTestCase):
    """Checks a package keeps to its four layers (see ``siliconie.kernel.layers``). Subclass it and name the package:

        class IdentityLayers(LayerTests):
            package = "siliconie.identity"
    """

    package = ""

    @classmethod
    def setUpClass(cls) -> None:
        if not cls.package:
            raise unittest.SkipTest("no package named")
        super().setUpClass()

    def test_every_layer_is_present(self) -> None:
        from .layers import missing_layers

        self.assertEqual(missing_layers(self.package), [])

    def test_dependencies_point_inward(self) -> None:
        from .layers import check

        self.assertEqual([str(v) for v in check(self.package)], [])
