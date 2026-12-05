"""The permission catalogue, read from what the installed packages declare. Never stored."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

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


def _label(code: str) -> str:
    """A readable name for a permission no package labelled: ``form.response.read`` -> "Response: read"."""
    parts = code.split(".")[1:] or [code]
    thing = " ".join(parts[:-1]).replace("_", " ") or parts[-1]
    return f"{thing[:1].upper()}{thing[1:]}: {parts[-1].replace('_', ' ')}" if len(parts) > 1 else thing


def by_package() -> list[dict[str, Any]]:
    """Every package's permissions that a container can use, with what each lets people do (a lazy text the
    interface puts in the caller's language) and whether the package suggests it for every member. Those only for
    the root, and those anyone may use without signing in, are left out: there is nothing to choose about them."""
    cat = catalogue()
    out = []
    for name, m in sorted(installed.items()):
        suggested = {p for r in m.roles if r.name == "member" for p in r.permissions}
        rows = [{"code": p, "label": m.permission_labels.get(p) or _label(p), "member": p in suggested}
                for p in m.permissions
                if p in cat.permissions and p not in cat.root_only and p not in cat.public]
        if rows:
            out.append({"name": name, "summary": m.summary, "tier": m.tier, "permissions": rows})
    return out
