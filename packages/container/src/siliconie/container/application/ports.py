"""Container's ports: the contracts its storage and template requirements are plugged in through, and small helpers
the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, contract, registry
from siliconie.kernel.vault import digest as _digest

from ..domain.errors import Blocked, Rejected
from ..domain.repositories import (Builds, Containers, ContainerSettings, Invitations, JoinRequests, Kinds,
                                   Memberships, Templates)


@contract
class Store(Contract):
    """Where container keeps its records."""

    name = "container.store"
    mode = Mode.ONE

    kinds: Kinds
    containers: Containers
    memberships: Memberships
    invitations: Invitations
    requests: JoinRequests
    templates: Templates
    builds: Builds
    settings: ContainerSettings


@contract
class TemplateRequirement(Contract):
    """A condition a template may require before it is built, such as a paid plan or a filled form. The package
    that knows the condition plugs in a check for its ``key``. A template that names a key no active plug-in
    checks is refused: a condition nobody checks is never skipped."""

    name = "container.template_requirement"
    mode = Mode.ALL
    key: str = ""

    def check(self, ctx: Any, template: str, options: Any, parent: UUID | None) -> None:
        """Return to allow; raise a kernel error (such as ``Forbidden``) to refuse."""
        raise NotImplementedError

    def evidence(self, ctx: Any, template: str, options: Any, person: UUID) -> dict[str, Any] | None:
        """What to keep with a build that waits for approval, so staff can see what met the condition, such as
        which answer to a form. Only ids and codes: ``show`` reads the rest when staff look."""
        return None

    def show(self, ctx: Any, evidence: dict[str, Any]) -> list[dict[str, Any]]:
        """What staff see of kept evidence, as ``{"label": …, "value": …}`` lines."""
        return []

    def asks(self, ctx: Any, options: Any) -> dict[str, Any] | None:
        """What a person must do to meet the condition, for the app that builds the template: which form to fill,
        say. Nothing secret: anyone who may build the template sees it."""
        return None


@contract
class MemberGuard(Contract):
    """Asked before a member is suspended or removed, or leaves. A package that needs someone to stay (the last
    owner of a container, say) refuses by raising a kernel error such as ``Conflict``."""

    name = "container.member_guard"
    mode = Mode.ALL

    def check(self, ctx: Any, container_id: UUID, member_id: UUID, action: str) -> None:
        """``action`` is ``suspend``, ``remove`` or ``leave``. Return to allow; raise to refuse."""
        raise NotImplementedError


@contract
class RoleGuard(Contract):
    """Asked before roles are promised to someone who is not a member yet: by an invitation, or when an
    administrator adds a person. The package that keeps roles refuses a role that is not offered here, or that the
    person promising it does not hold, by raising a kernel error."""

    name = "container.role_guard"
    mode = Mode.ALL

    def check(self, ctx: Any, container_id: UUID, roles: list[str]) -> None:
        """Return to allow; raise to refuse."""
        raise NotImplementedError


def check_promised(ctx: Any, container_id: UUID, roles: list[str]) -> None:
    """Roles promised by an invitation or an addition must be ones the promiser may give."""
    if not roles:
        return
    for impl in registry.active("container.role_guard"):
        impl.check(ctx, container_id, roles)


def guard(ctx: Any, container_id: UUID, member_id: UUID, action: str) -> None:
    for impl in registry.active("container.member_guard"):
        impl.check(ctx, container_id, member_id, action)


def store() -> Store:
    return registry.one("container.store")


def requirement(key: str) -> TemplateRequirement | None:
    for impl in registry.active("container.template_requirement"):
        if impl.key == key:
            return impl
    return None


def now() -> datetime:
    return datetime.now(timezone.utc)


def digest(purpose: str, value: str) -> str:
    """A keyed digest for a code container looks up but never keeps."""
    return _digest(f"container.{purpose}", value)


@contextmanager
def refusals() -> Iterator[None]:
    """Turn the domain's refusals into the kernel's errors."""
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Blocked as exc:
        raise Conflict(exc.message or None, code=exc.code) from None
