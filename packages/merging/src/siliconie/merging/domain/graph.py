"""Where two revisions come from: the newest revisions both have behind them."""
from __future__ import annotations

import heapq
from collections.abc import Callable
from uuid import UUID

Row = tuple[UUID, int, UUID | None, UUID | None]  # id, number, parent, merged

_A, _B, _OLD = 1, 2, 4


class Graph:
    """Revisions, read in runs from the newest down. ``read(upto)`` answers a run of rows from number ``upto`` down;
    a revision's number is above those of everything before it."""

    def __init__(self, newest: int, read: Callable[[int], list[Row]]) -> None:
        self._read, self._next = read, newest
        self._rows: dict[UUID, Row] = {}

    def _row(self, revision: UUID) -> Row:
        while revision not in self._rows:
            run = self._read(self._next) if self._next > 0 else []
            if not run:
                raise KeyError(revision)
            self._rows.update({r[0]: r for r in run})
            self._next = run[-1][1] - 1
        return self._rows[revision]

    def number(self, revision: UUID) -> int:
        return self._row(revision)[1]

    def before(self, revision: UUID) -> list[UUID]:
        return [x for x in self._row(revision)[2:] if x]

    def common(self, a: UUID, b: UUID) -> list[UUID]:
        """The newest revisions behind both, leaving out any that is behind another of them. More than one when the
        two took in the same branches separately."""
        marks = {a: _A}
        marks[b] = marks.get(b, 0) | _B
        queue = [(-self.number(x), x) for x in marks]
        heapq.heapify(queue)
        found, done = [], set()
        while any(not marks[x] & _OLD for _, x in queue):
            _, revision = heapq.heappop(queue)
            if revision in done:
                continue
            done.add(revision)
            mark = marks[revision]
            if mark & (_A | _B) == _A | _B:
                if not mark & _OLD:
                    found.append(revision)
                mark |= _OLD
            for x in self.before(revision):
                marks[x] = marks.get(x, 0) | mark
                heapq.heappush(queue, (-self.number(x), x))
        return found

    def behind(self, revision: UUID, head: UUID) -> bool:
        """Is ``revision`` the head itself, or behind it?"""
        floor, queue, seen = self.number(revision), [head], {head}
        while queue:
            x = queue.pop()
            if x == revision:
                return True
            for y in self.before(x):
                if y not in seen and self.number(y) >= floor:
                    seen.add(y)
                    queue.append(y)
        return False
