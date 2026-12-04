"""The parts of the client contract handlers use: what the actor may do with a record, and paging.

    @dataclass
    class ListNotes(Page):
        pass

    @query("notes.note.list", permission="notes.note.read")
    def list_notes(ctx, data: ListNotes):
        rows = visible(ctx, "notes.note.read", Note.objects.all())
        return paginate(ctx, rows, data, lambda n: {
            "id": n.id, "title": n.title,
            "can": can(ctx, {"edit": "notes.note.update", "delete": "notes.note.delete"},
                       ResourceRef("notes.note", n.id)),
        })

Every list is paged with an opaque cursor; a client asks for the next page with the ``next`` it was given.
A cursor is signed and bound to its container and operation, so it cannot be altered or used elsewhere.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping

from .context import Context
from .errors import Forbidden, Invalid
from .refs import ResourceRef

MAX_PAGE = 200


@dataclass
class Page:
    """Inherit from this in a query's input to make it paged."""

    cursor: str = ""
    limit: int = 50


def allowed(ctx: Context, permission: str, resource: ResourceRef | None = None) -> bool:
    from .pipeline import authorize

    try:
        authorize(ctx, permission, resource)
    except Forbidden:
        return False
    return True


def can(ctx: Context, actions: Mapping[str, str], resource: ResourceRef | None = None) -> list[str]:
    """The names of the actions (name -> permission) this actor may take on a record."""
    return [name for name, permission in actions.items() if allowed(ctx, permission, resource)]


def _cursor_data(ctx: Context, last: Any) -> bytes:
    return f"{ctx.container.id}|{ctx.operation}|{last}".encode()


def paginate(ctx: Context, rows: Any, page: Page, shape: Callable[[Any], Any] = lambda r: r) -> dict[str, Any]:
    """One page of ``rows`` (a query set whose ids grow with time, such as UUID version 7), oldest first."""

    def fetch(after: str | None, limit: int) -> list[Any]:
        return list((rows.filter(id__gt=after) if after else rows).order_by("id")[:limit])

    return page_of(ctx, fetch, page, shape)


def page_of(ctx: Context, fetch: Callable[[str | None, int], list[Any]], page: Page,
            shape: Callable[[Any], Any] = lambda r: r) -> dict[str, Any]:
    """One page from ``fetch(after, limit)``, which answers up to ``limit`` items with an ``id`` greater than
    ``after`` (or from the start), in id order. For packages that keep their queries out of sight."""
    from .vault import sign, verify

    if not 1 <= page.limit <= MAX_PAGE:
        raise Invalid(fields={"limit": "out_of_range"})
    after = None
    if page.cursor:
        last, _, signature = page.cursor.partition("~")
        if not last or not verify("kernel.cursor", _cursor_data(ctx, last), signature):
            raise Invalid(fields={"cursor": "invalid"})
        after = last
    items = fetch(after, page.limit + 1)
    more = len(items) > page.limit
    items = items[: page.limit]
    nxt = None
    if more:
        last = str(items[-1].id)
        nxt = f"{last}~{sign('kernel.cursor', _cursor_data(ctx, last))}"
    return {"items": [shape(r) for r in items], "next": nxt}


def capabilities(ctx: Context) -> list[dict[str, str]]:
    """The operations this actor may run in this container: what the client can offer here."""
    from .audiences import offered
    from .errors import NotEntitled
    from .operations import operations
    from .packages import enabled
    from .pipeline import _entitle

    out = []
    for op in sorted(operations.all(), key=lambda o: o.name):
        if op.internal or not enabled(op.package, ctx.container):
            continue
        if ctx.audience and not offered(op, ctx.audience):
            continue
        if ctx.actor.anonymous and not op.anonymous:
            continue
        if not allowed(ctx, op.permission):
            continue
        try:
            _entitle(ctx, op)
        except NotEntitled:
            continue
        out.append({"operation": op.name, "kind": op.kind, "audiences": list(op.audiences)})
    return out
