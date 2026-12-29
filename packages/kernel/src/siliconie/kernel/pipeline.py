"""The command pipeline. Every command and query runs through it, whatever channel it came from:

1. Receive       the interface turns the request into an operation name and input
2. Authenticate  the active authenticators prove the actor
3. Container     the container is resolved with its path to the root, and must be active
4. Validate      input is read into the operation's dataclass; unknown fields are refused
5. Limit         rate limits and idempotency keys
6. Authorize     every active authorizer is asked; any refusal wins; entitlements are checked
7. Handle        the handler runs in one transaction, with the context bound and isolation set
8. Record        the audit entry (and the handler's events) are written in that transaction
9. Respond       the result as JSON-safe data

A refusal at any step stops the operation and is audited. No plug-in can skip steps 2, 3, 6, 7 or 8.
"""
from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from dataclasses import dataclass, field, replace
from typing import Any, Mapping
from uuid import UUID

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from .audit import UNSCOPED_CHAIN, AuditEntry
from .context import Context, bind
from .contracts import Credentials, Decision, registry
from .errors import ConfigurationError, Forbidden, Invalid, KernelError, Limited, NotEntitled, NotFound, Unauthenticated
from .ids import new_id
from .operations import Limit, Operation, operations
from .packages import enabled
from .refs import ANONYMOUS, SYSTEM, ActorRef, ContainerRef, ResourceRef
from .schema import dump, fingerprint, load

USER_AGENT_LENGTH = 300


@dataclass(frozen=True)
class Request:
    operation: str
    input: Mapping[str, Any] | None = None
    container: UUID | str | None = None
    credentials: Credentials = field(default_factory=Credentials)
    channel: str = "python"
    locale: str = "en"
    audience: str = ""  # the interface the request came through; empty for code calling the kernel directly
    idempotency_key: str = ""
    request_id: UUID = field(default_factory=new_id)


@dataclass(frozen=True)
class Response:
    data: Any
    request_id: UUID
    replayed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"data": self.data, "request_id": str(self.request_id)}


@dataclass
class _Trace:
    """What is known so far, for the audit entry of a refusal."""

    request: Request
    op: Operation | None = None
    actor: ActorRef | None = None
    container: ContainerRef | None = None
    resource: ResourceRef | None = None
    ctx: Context | None = None


def execute(request: Request, *, system: bool = False) -> Response:
    """Run an operation. ``system=True`` runs it as the system actor instead of authenticating credentials; it is
    for the kernel's own workers (jobs), and the system actor is still authorized and audited like anyone."""
    trace = _Trace(request)
    try:
        op = operations.get(request.operation)
        if op is None:
            raise NotFound(_("No such operation."), code="unknown_operation")
        trace.op = op
        if request.audience:
            from .audiences import audiences, offered

            if audiences.get(request.audience) is None or not offered(op, request.audience):
                raise NotFound(_("No such operation."), code="unknown_operation")

        actor = SYSTEM if system else authenticate(request.credentials)                 # 2
        trace.actor = actor
        if actor.anonymous and not op.anonymous:
            raise Unauthenticated()

        container = _container(request.container)                                       # 3
        trace.container = container
        if not enabled(op.package, container):
            raise NotFound(_("No such operation."), code="unknown_operation")
        ctx = Context(actor=actor, container=container, request_id=request.request_id, now=timezone.now(),
                      channel=request.channel, locale=request.locale, operation=op.name,
                      audience=request.audience, address=request.credentials.address[:64],
                      user_agent=request.credentials.get("user-agent")[:USER_AGENT_LENGTH])
        trace.ctx = ctx

        data = _input(op, request.input)                                                # 4

        _limit(ctx, op, request)                                                        # 5
        key, print_ = request.idempotency_key, ""
        if op.kind == "command" and key:
            print_ = fingerprint(op.name, request.input or {})
            stored = registry.one("kernel.idempotency").recall(ctx, key, op.name, print_)
            if stored is not None:
                return Response(stored["response"], request.request_id, replayed=True)

        resource = ResourceRef(op.resource, getattr(data, "id", None)) if op.resource else None
        trace.resource = resource
        if op.internal and not actor.system:
            raise Forbidden(_("Only the system runs this operation."), code="internal_operation")
        decision = authorize(ctx, op.permission, resource)                              # 6
        if not op.internal:
            # A licence decides what people may use. Internal operations only finish work that something
            # entitled started, such as removing a deleted file's bytes, so they run whatever the licence.
            _entitle(ctx, op)

        with transaction.atomic():                                                      # 7
            isolate(ctx)
            with bind(ctx):
                result = op.handler(ctx, data) if op.input is not None else op.handler(ctx)
                out = dump(result)
                if op.kind == "command" and decision.tell and not actor.system:
                    _tell(ctx, op, resource, decision)
                if op.kind == "command" or decision.audit:                              # 8
                    _audit(trace, "ok", decided_by=decision.by)
                    if key:
                        registry.one("kernel.idempotency").remember(ctx, key, op.name, print_, out)
        return Response(out, request.request_id)                                        # 9
    except KernelError as exc:
        exc.locale = exc.locale or request.locale
        _audit(trace, "refused", code=exc.code, decided_by=exc.decided_by)
        raise
    except Exception:
        _audit(trace, "failed", code="internal")
        raise


# Steps --------------------------------------------------------------------------------------------------------

def authenticate(credentials: Credentials) -> ActorRef:
    for authenticator in registry.active("kernel.authentication"):
        actor = authenticator.authenticate(credentials)
        if actor is not None:
            return actor
    return ANONYMOUS


def _container(raw: UUID | str | None) -> ContainerRef:
    if raw is None or raw == "":
        raise Invalid(_("Every request names its container."), code="container_required",
                      fields={"container": "required"})
    try:
        cid = raw if isinstance(raw, UUID) else UUID(str(raw))
    except ValueError:
        raise Invalid(fields={"container": "uuid_expected"}) from None
    found = registry.one("kernel.container_directory").resolve(cid)
    if found is None or not found.active:
        raise NotFound(_("No such container."), code="container_not_found")
    return found


def _input(op: Operation, raw: Mapping[str, Any] | None) -> Any:
    if op.input is None:
        if raw:
            raise Invalid(fields={name: "unknown_field" for name in raw})
        return None
    return load(op.input, raw or {})


# A command that declares no limit of its own still has these, so no one can flood the platform through it.
DEFAULT_COMMAND_LIMITS = (Limit(120, 60), Limit(3000, 3600))


def _server_limits() -> dict[str, list[Limit]]:
    given = getattr(settings, "SILICONIE", {}).get("rate_limits") or {}
    out: dict[str, list[Limit]] = {}
    for name, limits in given.items():
        try:
            out[name] = [Limit(**x) for x in limits]
        except TypeError:
            raise ConfigurationError(f"SILICONIE['rate_limits'][{name!r}] must be a list of count, seconds and per") \
                from None
        if not out[name] or any(not isinstance(v, int) or v < 1 for x in out[name] for v in (x.count, x.seconds)) \
                or any(x.per not in ("actor", "container", "address") for x in out[name]):
            raise ConfigurationError(f"SILICONIE['rate_limits'][{name!r}] needs limits of at least one")
    return out


def _limits(ctx: Context, op: Operation) -> list[Limit]:
    """The operation's declared limits, plus a tighter one a container may set in ``kernel.rate_limits``:
    ``{"notes.note.create": {"count": 10, "seconds": 60}}``. A container can tighten a limit, never loosen it.
    A command that declares none gets ``DEFAULT_COMMAND_LIMITS`` per actor; the system and internal jobs get none.
    Only whoever runs the server can replace an operation's declared limits, in Django's settings: more people behind
    one network address, such as a class signing up together. ``SILICONIE = {"rate_limits": {"identity.sign_up.start":
    [{"count": 100, "seconds": 300, "per": "address"}]}}``."""
    from .settings import resolve

    limits = _server_limits().get(op.name) or list(op.limits)
    if not limits and op.kind == "command" and not op.internal and not ctx.actor.system:
        limits = list(DEFAULT_COMMAND_LIMITS)
    extra = (resolve("kernel.rate_limits", ctx.container) or {}).get(op.name)
    if isinstance(extra, dict) and isinstance(extra.get("count"), int) and isinstance(extra.get("seconds"), int):
        limits.append(Limit(max(extra["count"], 1), max(extra["seconds"], 1), "actor"))
    return limits


def _limit(ctx: Context, op: Operation, request: Request) -> None:
    limits = _limits(ctx, op)
    if not limits:
        return
    limiter = registry.one("kernel.rate_limiter")
    for limit in limits:
        if limit.per == "container":
            who = str(ctx.container.id)
        elif limit.per == "address" or ctx.actor.anonymous:
            who = request.credentials.address or "unknown"
        else:
            who = str(ctx.actor.id)
        if not limiter.hit(f"{op.name}|{limit.per}|{who}|{limit.count}/{limit.seconds}", limit.count, limit.seconds):
            raise Limited()


def authorize(ctx: Context, permission: str, resource: ResourceRef | None = None) -> Decision:
    """Ask every active authorizer. Any refusal wins; if nobody allows, the answer is no.

    A permission that falls under another (a subtype's under its base's: the manifest's ``permission_parents``)
    is also granted to whoever holds the one above it: each is tried in turn, nearest first, and the first one
    allowed wins. If none is, the refusal for the permission itself is raised."""
    from .hierarchy import types

    chain = types.covering(permission)
    first: Forbidden | None = None
    for p in chain:
        try:
            return _authorize_one(ctx, p, resource)
        except Forbidden as exc:
            first = first or exc
    assert first is not None
    raise first


def _authorize_one(ctx: Context, permission: str, resource: ResourceRef | None) -> Decision:
    allowed: Decision | None = None
    for authorizer in registry.active("kernel.authorizer"):
        decision = authorizer.decide(ctx, permission, resource)
        if decision is None:
            continue
        name = authorizer.plugin or type(authorizer).__name__
        decision = replace(decision, by=f"{name}:{decision.by}"[:100] if decision.by else name)
        if not decision.allowed:
            exc = Forbidden(code=decision.code or None)
            exc.decided_by = decision.by
            raise exc
        allowed = allowed or decision
    if allowed is None:
        exc = Forbidden()
        exc.decided_by = "none"
        raise exc
    return allowed


def visible(ctx: Context, permission: str, rows: Any) -> Any:
    """Narrow a query's rows to those every active authorizer lets this actor see. For a permission under
    another, the nearest one the actor holds decides."""
    from .hierarchy import types

    chain = types.covering(permission)
    if len(chain) > 1:
        for p in chain:
            try:
                _authorize_one(ctx, p, None)
            except Forbidden:
                continue
            permission = p
            break
    for authorizer in registry.active("kernel.authorizer"):
        rows = authorizer.filter(ctx, permission, rows)
    return rows


def _entitle(ctx: Context, op: Operation) -> None:
    for judge in registry.active("kernel.entitlements"):
        if judge.entitled(ctx, op.name) is False:
            raise NotEntitled()


def isolate(ctx: Context) -> None:
    """Tell the database which container this transaction works in, for row-level security. The settings last
    until the transaction ends."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT set_config('siliconie.container', %s, true), set_config('siliconie.boundary', %s, true), "
            "set_config('siliconie.system', %s, true)",
            [str(ctx.container.id), str(ctx.container.boundary), "on" if ctx.actor.system else "off"])


def _tell(ctx: Context, op: Operation, resource: ResourceRef | None, decision: Decision) -> None:
    """Announce a change the decision says the place should hear of, in the command's transaction."""
    from .kernel_operations import ChangeTold

    notes = ctx.notes
    resource_id = notes.resource_id if notes is not None and notes.resource_id else (
        str(resource.id) if resource and resource.id is not None else "")
    ctx.emit(ChangeTold(operation=op.name, actor=ctx.actor.id, container=ctx.container.id,
                        resource_type=resource.type if resource else "", resource_id=resource_id[:200],
                        decided_by=decision.by[:100]))


def _audit(trace: _Trace, outcome: str, *, code: str = "", decided_by: str = "") -> None:
    """Write the audit entry: for every command that succeeded, and for every refusal or failure."""
    op, actor, container, resource = trace.op, trace.actor, trace.container, trace.resource
    notes = trace.ctx.notes if trace.ctx is not None and outcome == "ok" else None
    resource_id = str(resource.id) if resource and resource.id is not None else ""
    if notes is not None and notes.resource_id:
        resource_id = notes.resource_id
    entry = AuditEntry(
        at=timezone.now(), operation=op.name if op else trace.request.operation[:200],
        outcome=outcome,  # type: ignore[arg-type]
        request_id=trace.request.request_id, channel=trace.request.channel, audience=trace.request.audience[:30],
        actor_id=actor.id if actor else None, actor_kind=actor.kind if actor else "",
        container_id=container.id if container else None,
        chain=container.boundary if container else UNSCOPED_CHAIN,
        resource_type=resource.type if resource else "",
        resource_id=resource_id[:200], code=code, decided_by=decided_by,
        changed=tuple(sorted(notes.changed)) if notes is not None else ())
    registry.one("kernel.audit_sink").write(entry)
