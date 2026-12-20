"""Carrying a tree from one repository to the other: the same items and files under the ids they have there."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from siliconie.versions.interface import api as versions

from ..domain import entities as e
from ..domain.errors import Refused
from .ports import store

Node = dict[str, Any]  # {"id", "type", "parent", "content"}


class Carrier:
    """``inward`` brings the original's items into the copy; otherwise the copy's go to the original."""

    def __init__(self, fork: UUID, kind: str, source: tuple[Context, UUID], target: Context, *, inward: bool) -> None:
        self.fork, self.inward, self.target = fork, inward, target
        self.source, self.source_id = source
        self.files = {t["type"]: {f["key"]: f["many"] for f in t["fields"] if f["kind"] == "file"}
                      for t in (versions.kind(kind) or {"items": []})["items"]}

    def _twins(self, what: str, ids: list[UUID]) -> dict[UUID, UUID]:
        known = store().twins
        return (known.ours if self.inward else known.theirs)(self.fork, what, ids)

    def _keep(self, what: str, made: dict[UUID, UUID]) -> None:
        store().twins.add(self.fork, what, [(a, b) if self.inward else (b, a) for a, b in made.items()])

    def carry(self, nodes: list[Node], common: tuple[list[Node], list[Node]] | None = None) -> list[Node]:
        """As ``versions.put`` takes them. ``common`` is a tree both have, as it is in each, (from, to): what did not
        change since keeps the content it has there."""
        ids = self._twins(e.ITEM, [x["id"] for x in nodes])
        made = {x["id"]: new_id() for x in nodes if x["id"] not in ids}
        self._keep(e.ITEM, made)
        ids |= made
        same = self._same(common) if common else {}
        fresh = [x for x in nodes if (x["id"], x["content"]) not in same]
        said = versions.contents(self.source, self.source_id, [x["content"] for x in fresh])
        if any(c["erased"] for c in said.values()):
            raise Refused("forks_erased")
        files = self._files([(x["type"], said[x["content"]]["fields"]) for x in fresh])
        return [{"id": ids[x["id"]], "type": x["type"], "parent": ids[x["parent"]] if x["parent"] else None,
                 "content": same.get((x["id"], x["content"])) or self._say(x["type"], said[x["content"]], files)}
                for x in nodes]

    def _same(self, common: tuple[list[Node], list[Node]]) -> dict[tuple[UUID, UUID], UUID]:
        """(item, content) here -> its content there"""
        ids = self._twins(e.ITEM, [x["id"] for x in common[0]])
        there = {x["id"]: x["content"] for x in common[1]}
        return {(x["id"], x["content"]): there[ids[x["id"]]] for x in common[0] if ids.get(x["id"]) in there}

    def _files(self, said: list[tuple[str, dict[str, Any]]]) -> dict[str, str]:
        named = list(dict.fromkeys(x for kind, values in said for key, many in self.files.get(kind, {}).items()
                                   if key in values for x in (values[key] if many else [values[key]])))
        known = {str(a): str(b) for a, b in self._twins(e.FILE, [UUID(x) for x in named]).items()}
        missing = [x for x in named if x not in known]
        if len(missing) > e.MAX_FILES:
            raise Refused("forks_too_many_files")
        made = {x: versions.copy_file(self.source, x, self.target) for x in missing}
        self._keep(e.FILE, {UUID(a): UUID(b) for a, b in made.items()})
        return known | made

    def _say(self, kind: str, said: dict[str, Any], files: dict[str, str]) -> dict[str, Any]:
        values = dict(said["fields"])
        for key, many in self.files.get(kind, {}).items():
            if key in values:
                values[key] = [files[x] for x in values[key]] if many else files[values[key]]
        return {"title": said["title"], "body": said["body"], "fields": values}
