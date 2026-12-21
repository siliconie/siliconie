"""Links for other packages. A package whose things can be linked plugs in an ``End`` (``interface.ends``), and
calls ``forget`` when one of its things goes, or ``forget_within`` when a larger thing goes with all its parts."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context

from ..application import linking
from ..application.ports import refusals
from . import shapes


def create(ctx: Context, kind: str, from_type: str, from_id: Any, to_type: str, to_id: Any, note: str = ""
           ) -> dict[str, Any]:
    """As the person in ``ctx``, or as the system, which makes links that stand."""
    with refusals():
        return shapes.link(linking.create(ctx, kind, from_type, from_id, to_type, to_id, note))


def of(ctx: Context, type_: str, thing_id: Any, *, kinds: list[str] | None = None, limit: int = 200
       ) -> list[dict[str, Any]]:
    """The thing's links both ways that the person may see, oldest first."""
    with refusals():
        return [shapes.link(x) for x in linking.listed(ctx, type_, thing_id, kinds=kinds, limit=limit)]


def remove(ctx: Context, link_id: Any) -> None:
    with refusals():
        linking.remove(ctx, link_id)


def forget(ctx: Context, type_: str, thing_id: Any) -> int:
    """The thing is gone: so are its links, both ways. Answers how many."""
    return linking.forget(type_, str(thing_id))


def forget_within(ctx: Context, type_: str, within: Any) -> int:
    """A larger thing is gone with its parts: the links of every thing of ``type_`` that was part of it go."""
    return linking.forget_within(type_, str(within))
