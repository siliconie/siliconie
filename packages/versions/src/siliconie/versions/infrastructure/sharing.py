"""Repositories and their items as things a private link may show, where sharing is installed. Those whose own package
manages them are left out: that package can plug them in itself.

Sharing one takes ``versions.manage`` in its place. The holder of a link sees titles, bodies, fields and files, of the
whole repository or of one item with everything under it. They see no history, no other branches and no people. The
option ``at`` picks what they see: a branch's id for its latest, a revision's to stay with it; the main branch's latest
without one."""
from __future__ import annotations

import dataclasses
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, allowed, on, plugin, registry

from siliconie.sharing.interface import api as sharing
from siliconie.sharing.interface.subjects import Refused, Rejected, Subject

from ..application import reading, repositories
from ..application.ports import files, kind_of, store
from ..domain import entities as e
from ..domain.errors import Refused as OwnRefused

MANAGE = "versions.manage"


def _uuid(value: Any) -> UUID | None:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        return None


class _Shared(Subject):
    """What both have in common. ``_home`` finds the repository, ``_root`` the item it is about, if only one."""

    def _home(self, thing_id: str) -> e.Repository | None:
        raise NotImplementedError

    def _root(self, thing_id: str) -> UUID | None:
        return None

    def place(self, ctx: Any, thing_id: str) -> UUID | None:
        found = self._home(thing_id)
        kind = kind_of(found.kind) if found is not None else None
        return found.container_id if kind is not None and not kind.managed else None

    def can_share(self, ctx: Any, thing_id: str) -> bool:
        place = self.place(ctx, thing_id)
        there = registry.one("kernel.container_directory").resolve(place) if place is not None else None
        return there is not None and allowed(dataclasses.replace(ctx, container=there), MANAGE)

    def clean(self, ctx: Any, thing_id: str, options: dict[str, Any]) -> dict[str, Any]:
        if set(options) - {"at"}:
            raise Rejected("options", "versions_share_options")
        if not options.get("at"):
            return {}
        try:
            shown = self._at(ctx, thing_id, {"at": str(options["at"])})
        except OwnRefused:
            shown = None
        if shown is None:
            raise Rejected("options", "versions_share_options")
        return {"at": str(options["at"])}

    def _at(self, ctx: Any, thing_id: str, options: dict[str, Any]) -> reading.At | None:
        """The tree the link shows, or None when there is nothing to see in it."""
        if self.place(ctx, thing_id) != ctx.container.id:
            return None
        shown = reading.at(ctx, self._home(thing_id).id, options.get("at"))
        root = self._root(thing_id)
        return shown if shown.revision is not None and (root is None or root in shown.tree) else None

    def view(self, ctx: Any, thing_id: str, options: dict[str, Any]) -> dict[str, Any] | None:
        try:
            shown = self._at(ctx, thing_id, options)
        except OwnRefused:
            shown = None
        if shown is None:
            return None
        root, tree = self._root(thing_id), shown.tree
        rows = [(i, depth, tree.entries[i].parent) for i, depth in tree.walk(root)]
        if root is not None:  # it is the top here; what it is under is not the holder's business
            rows = [(root, 1, None), *((i, depth + 1, parent) for i, depth, parent in rows)]
        types = store().items.types(shown.repository.id, [i for i, _, _ in rows])
        titles = store().contents.titles([tree.entries[i].content for i, _, _ in rows])
        items = [{"id": i, "type": types.get(i, ""), "parent": parent, "depth": depth,
                  "title": titles.get(tree.entries[i].content, "")} for i, depth, parent in rows]
        whole = root is None
        return {"title": shown.repository.title if whole else items[0]["title"],
                "description": shown.repository.description if whole else "", "kind": shown.repository.kind,
                "saved_at": shown.revision.created_at, "items": items}

    def _inside(self, ctx: Any, thing_id: str, options: dict[str, Any], parts: list[str]) -> tuple[reading.At, list]:
        """The parts' contents, for parts that are in what the link shows."""
        keys = [_uuid(p) for p in parts]
        try:
            shown = self._at(ctx, thing_id, options)
            root = self._root(thing_id)
            if shown is None or any(k is None or k not in shown.tree or not (
                    root is None or shown.tree.inside(k, root)) for k in keys):
                raise Refused("no_such_shared_part")
            return shown, reading.items(shown, keys)
        except OwnRefused:
            raise Refused("no_such_shared_part") from None

    def parts(self, ctx: Any, thing_id: str, options: dict[str, Any], parts: list[str]) -> list[dict[str, Any]]:
        _, found = self._inside(ctx, thing_id, options, parts)
        return [{"id": i, "title": x.title, "body": x.body, "fields": x.fields, "erased": x.erased_at is not None}
                for i, x in found]

    def file(self, ctx: Any, thing_id: str, options: dict[str, Any], part: str, file: str) -> dict[str, Any]:
        _, [(_, content)] = self._inside(ctx, thing_id, options, [part])
        if file not in content.files:
            raise Refused("no_such_shared_part")
        return files().link(ctx, file)


@plugin("versions_repository_shares", default=True)
class Repositories(_Shared):
    type = e.REPOSITORY

    def _home(self, thing_id: str) -> e.Repository | None:
        key = _uuid(thing_id)
        return store().repositories.get(key) if key is not None else None

    def about(self, ctx: Any, thing_ids: list[str]) -> dict[str, dict[str, Any]]:
        found = {i: self._home(i) for i in thing_ids}
        return {i: {"title": r.title, "link": f"/repositories/{r.id}"} for i, r in found.items() if r is not None}


@plugin("versions_item_shares", default=True)
class Items(_Shared):
    type = e.ITEM

    def _home(self, thing_id: str) -> e.Repository | None:
        key = _uuid(thing_id)
        home = store().items.repositories_of([key]).get(key) if key is not None else None
        return store().repositories.get(home) if home is not None else None

    def _root(self, thing_id: str) -> UUID | None:
        return _uuid(thing_id)

    def within(self, ctx: Any, thing_id: str) -> str:
        found = self._home(thing_id)
        return str(found.id) if found else ""

    def about(self, ctx: Any, thing_ids: list[str]) -> dict[str, dict[str, Any]]:
        homes = store().items.repositories_of([k for k in map(_uuid, thing_ids) if k is not None])
        by_repo: dict[UUID, list[UUID]] = {}
        for key, home in homes.items():
            by_repo.setdefault(home, []).append(key)
        out: dict[str, dict[str, Any]] = {}
        for home, keys in by_repo.items():
            repo = store().repositories.get(home)
            head = repositories.revision_at(repo)
            entries = store().revisions.entries(head.id) if head is not None else {}
            titles = store().contents.titles([entries[k].content for k in keys if k in entries])
            for k in keys:
                out[str(k)] = {"title": titles.get(entries[k].content, "") if k in entries else "",
                               "within": repo.title, "link": f"/repositories/{home}/items/{k}"}
        return out


@on("versions.repository.removed")
def removed(ctx: Context, event: Any) -> None:
    sharing.forget(ctx, e.REPOSITORY, str(event.repository))
    sharing.forget_within(ctx, e.ITEM, str(event.repository))


PLUGINS = [Repositories, Items]
LISTENERS = [removed]
