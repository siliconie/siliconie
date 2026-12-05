"""The permission catalogue, read from what the installed packages declare. Never stored."""
from __future__ import annotations

from dataclasses import dataclass

from siliconie.kernel.audiences import ROOT, audiences
from siliconie.kernel.operations import operations
from siliconie.kernel.packages import installed


@dataclass(frozen=True)
class Catalogue:
    permissions: frozenset[str]
    root_only: frozenset[str]  # used only by operations of root-scoped audiences, such as ``platform``
    public: frozenset[str]  # used only by operations anyone may call without signing in
    audiences: dict[str, frozenset[str]]  # permission -> the audiences of the operations that use it


_memo: tuple[tuple[int, int], Catalogue] | None = None


def catalogue() -> Catalogue:
    global _memo
    ops = operations.all()
    stamp = (len(installed), len(ops))
    if _memo is not None and _memo[0] == stamp:
        return _memo[1]
    permissions = {p for m in installed.values() for p in m.permissions}
    used: dict[str, list] = {}
    for op in ops:
        if op.internal:  # only the system runs these; they say nothing about who else may use a permission
            continue
        used.setdefault(op.permission, []).append(op)
    root_only, public, by_audience = set(), set(), {}
    for p, ops_of in used.items():
        names = {a for op in ops_of for a in op.audiences}
        by_audience[p] = frozenset(names)
        if all(op.audiences and all(_root(a) for a in op.audiences) for op in ops_of):
            root_only.add(p)
        if all(op.anonymous for op in ops_of):
            public.add(p)
    found = Catalogue(frozenset(permissions), frozenset(root_only & permissions), frozenset(public & permissions),
                      by_audience)
    _memo = (stamp, found)
    return found


def _root(audience: str) -> bool:
    found = audiences.get(audience)
    return found is not None and found.scope == ROOT
